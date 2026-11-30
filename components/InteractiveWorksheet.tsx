"use client";

import { useCallback, useEffect, useState, type DragEvent, type MouseEvent } from "react";
import { QuestionDiagramFromMetadata } from "@/components/QuestionDiagram";
import { QuestionGraphFromMetadata } from "@/components/QuestionGraph";
import { hasAnswerDiagram } from "@/lib/diagram-metadata";
import { MultipleChoiceOptions } from "@/components/MultipleChoiceOptions";
import {
  InlineLatex,
  InstructionLatex,
  QuestionPrompt,
} from "@/components/QuestionPrompt";
import { QuestionContextMenu } from "@/components/QuestionContextMenu";
import { QuestionDifficultyBadge } from "@/components/QuestionDifficultyBadge";
import { QuestionSettingsModal } from "@/components/QuestionSettingsModal";
import { WorksheetWatermark } from "@/components/WorksheetWatermark";
import { columnStartNumber, distributeToColumns, insertAtIndex } from "@/lib/columns";
import { regenerateQuestion } from "@/lib/api";
import {
  adjustQuestionDifficulty,
  canStepQuestionDifficulty,
  readQuestionDifficulty,
  withQuestionDifficulty,
  type DifficultyDirection,
} from "@/lib/question-difficulty";
import {
  correctChoiceLabel,
  getMultipleChoiceChoices,
} from "@/lib/multiple-choice";
import type { QuestionTypeInfo, WorksheetDraft, WorksheetQuestion } from "@/lib/types";
import {
  clampSpacing,
  groupQuestionsByInstruction,
  removeQuestion,
  sharedHeaderInstruction,
  shouldShowSectionHeader,
  toWorksheetQuestion,
  updateQuestion,
} from "@/lib/worksheet";

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  if (target.isContentEditable) return true;
  return Boolean(target.closest("[contenteditable='true']"));
}

type InteractiveWorksheetProps = {
  worksheet: WorksheetDraft | null;
  types: QuestionTypeInfo[];
  /** Shown on the blank page before questions arrive. */
  pageTitle?: string;
  loading?: boolean;
  previewMode?: boolean;
  /** Blank-page line when `variant` is `page` and nothing is loading. */
  emptyLabel?: string;
  /**
   * `editor` is the generator surface (question cards plus the print layout).
   * `page` is only the print page: letter size, margins, columns, and header.
   */
  variant?: "editor" | "page";
  onChange: (worksheet: WorksheetDraft) => void;
  onError?: (message: string) => void;
};

type ContextMenuState = {
  x: number;
  y: number;
  questionId: string;
};

function allowDrop(event: DragEvent) {
  event.preventDefault();
  event.dataTransfer.dropEffect = "move";
}

type QuestionItemProps = {
  question: WorksheetQuestion;
  number: number;
  selected: boolean;
  dropBefore: boolean;
  dropAfter: boolean;
  dragging: boolean;
  onSelect: () => void;
  onContextMenu: (event: MouseEvent) => void;
  onDragStart: (event: DragEvent) => void;
  onDragEnd: () => void;
  onDragOver: (event: DragEvent) => void;
  onDrop: (event: DragEvent) => void;
};

function QuestionItem({
  question,
  number,
  selected,
  dropBefore,
  dropAfter,
  dragging,
  onSelect,
  onContextMenu,
  onDragStart,
  onDragEnd,
  onDragOver,
  onDrop,
}: QuestionItemProps) {
  const choices = getMultipleChoiceChoices(question.metadata);
  const difficulty = readQuestionDifficulty(question);

  return (
    <div
      className={`question-item interactive-only${selected ? " selected" : ""}${dragging ? " dragging" : ""}${dropBefore ? " drop-before" : ""}${dropAfter ? " drop-after" : ""}`}
      style={{ marginBottom: `calc(${question.spacing * 2.25}rem * var(--ws-space-scale, 1))` }}
      data-question-difficulty={difficulty == null ? "" : String(difficulty)}
      draggable
      onClick={onSelect}
      onContextMenu={onContextMenu}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragOver={onDragOver}
      onDrop={onDrop}
    >
      <div className="question-item-row">
        <span className="drag-handle" aria-hidden="true">
          ⋮⋮
        </span>
        <div className="question-content">
          <div className="question-prompt-row">
            <QuestionDifficultyBadge difficulty={difficulty} />
            <span className="question-number">{number}.</span>
            <QuestionPrompt content={question.prompt_latex} />
          </div>
          <QuestionGraphFromMetadata metadata={question.metadata} />
          <QuestionDiagramFromMetadata metadata={question.metadata} />
          {choices ? (
            <MultipleChoiceOptions
              choices={choices}
              questionId={question.id}
              interactive
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}

function SectionInstruction({ content }: { content: string }) {
  return (
    <p className="worksheet-section-instruction">
      <InstructionLatex content={content} />
    </p>
  );
}

function WorksheetPageHeader({
  title,
  headerInstruction,
}: {
  title: string;
  headerInstruction: string | null;
}) {
  return (
    <header className="worksheet-header">
      <h2>{title}</h2>
      <p className="worksheet-meta">
        <span>Name: ________________________</span>
        <span>Date: ______________</span>
      </p>
      {headerInstruction && (
        <p className="worksheet-instruction">
          <InstructionLatex content={headerInstruction} />
        </p>
      )}
    </header>
  );
}

/** Print columns shared by the generator page and the landing miniature. */
function WorksheetPrintMeasure({
  worksheet,
  columnCount,
}: {
  worksheet: WorksheetDraft;
  columnCount: number;
}) {
  const headerInstruction = sharedHeaderInstruction(worksheet.questions);
  const instructionGroups = groupQuestionsByInstruction(worksheet.questions);

  return (
    <div className="instruction-groups worksheet-print-measure">
      {instructionGroups.map((group) => {
        const columns = distributeToColumns(group.questions, columnCount);
        return (
          <div key={`print-group-${group.startIndex}`} className="instruction-group">
            {shouldShowSectionHeader(group.instruction, headerInstruction) && group.instruction && (
              <SectionInstruction content={group.instruction} />
            )}
            <div
              className="question-columns"
              data-columns={columns.length}
              style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
            >
              {columns.map((columnQuestions, columnIndex) => (
                <ol
                  key={`print-column-${group.startIndex}-${columnIndex}`}
                  className="question-list"
                  start={group.startIndex + columnStartNumber(columns, columnIndex)}
                >
                  {columnQuestions.map((question) => {
                    const index = worksheet.questions.findIndex((entry) => entry.id === question.id);
                    const choices = getMultipleChoiceChoices(question.metadata);
                    const difficulty = readQuestionDifficulty(question);
                    return (
                      <li
                        key={`print-${question.id}`}
                        className="worksheet-question"
                        value={index + 1}
                        data-question-difficulty={difficulty == null ? "" : String(difficulty)}
                        style={{
                          marginBottom: `calc(${question.spacing * 2.25}rem * var(--ws-space-scale, 1))`,
                        }}
                      >
                        <div className="question-prompt-row">
                          <QuestionDifficultyBadge difficulty={difficulty} />
                          <span className="question-number">{index + 1}.</span>
                          <div className="question-print-body">
                            <QuestionPrompt content={question.prompt_latex} />
                            <QuestionGraphFromMetadata metadata={question.metadata} />
                            <QuestionDiagramFromMetadata metadata={question.metadata} />
                            {choices ? (
                              <MultipleChoiceOptions
                                choices={choices}
                                questionId={question.id}
                              />
                            ) : null}
                          </div>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function InteractiveWorksheet({
  worksheet,
  types,
  pageTitle = "Math Practice",
  loading = false,
  previewMode = false,
  emptyLabel,
  variant = "editor",
  onChange,
  onError,
}: InteractiveWorksheetProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [dropIndex, setDropIndex] = useState<number | null>(null);
  const [contextMenu, setContextMenu] = useState<ContextMenuState | null>(null);
  const [settingsQuestionId, setSettingsQuestionId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const handleRegenerate = useCallback(
    async (questionId: string) => {
      if (!worksheet) return;
      const question = worksheet.questions.find((entry) => entry.id === questionId);
      if (!question) return;

      setBusyId(questionId);
      setContextMenu(null);
      try {
        const regenerated = await regenerateQuestion({
          type_id: question.topic,
          settings: question.generation_settings,
        });
        const next = toWorksheetQuestion(regenerated);
        onChange({
          ...worksheet,
          questions: updateQuestion(worksheet.questions, questionId, (current) => ({
            ...next,
            id: current.id,
            spacing: current.spacing,
            sectionId: current.sectionId,
            generation_settings: current.generation_settings,
          })),
        });
      } catch (err) {
        onError?.(err instanceof Error ? err.message : "Failed to regenerate question");
      } finally {
        setBusyId(null);
      }
    },
    [worksheet, onChange, onError],
  );

  const handleAdjustDifficulty = useCallback(
    async (questionId: string, direction: DifficultyDirection) => {
      if (!worksheet || busyId === questionId) return;
      const question = worksheet.questions.find((entry) => entry.id === questionId);
      if (!question) return;
      const adjusted = adjustQuestionDifficulty(question.generation_settings, direction);
      if (!adjusted) return;

      setBusyId(questionId);
      setContextMenu(null);
      try {
        const regenerated = await regenerateQuestion({
          type_id: question.topic,
          settings: adjusted.settings,
        });
        const next = toWorksheetQuestion(regenerated);
        onChange({
          ...worksheet,
          questions: updateQuestion(worksheet.questions, questionId, (current) => ({
            ...next,
            id: current.id,
            spacing: current.spacing,
            sectionId: current.sectionId,
            instruction_latex: current.instruction_latex ?? next.instruction_latex,
            generation_settings: withQuestionDifficulty(
              {
                ...current.generation_settings,
                ...next.generation_settings,
              },
              adjusted.difficulty,
            ),
          })),
        });
      } catch (err) {
        onError?.(err instanceof Error ? err.message : "Failed to regenerate question");
      } finally {
        setBusyId(null);
      }
    },
    [worksheet, busyId, onChange, onError],
  );

  useEffect(() => {
    if (!selectedId || settingsQuestionId !== null) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "r" && event.key !== "R") return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (isTypingTarget(event.target)) return;
      // Topic / settings modals own R while open.
      if (document.querySelector(".modal-root")) return;
      if (busyId === selectedId) return;

      event.preventDefault();
      void handleRegenerate(selectedId);
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedId, settingsQuestionId, busyId, handleRegenerate]);

  if (!worksheet || worksheet.questions.length === 0) {
    return (
      <section
        className={`panel preview worksheet-page${variant === "page" ? " worksheet-page--print" : ""}`}
        id="worksheet-preview"
        aria-busy={loading}
      >
        <header className="worksheet-header">
          <h2>{worksheet?.title || pageTitle}</h2>
          <p className="worksheet-meta">
            <span>Name: ________________________</span>
            <span>Date: ______________</span>
          </p>
        </header>
        <p className="worksheet-page-status">
          {loading ? "Building this page…" : (emptyLabel ?? "Choose a worksheet, or add a topic.")}
        </p>
      </section>
    );
  }

  const columnCount = worksheet.columns;
  const headerInstruction = sharedHeaderInstruction(worksheet.questions);
  const instructionGroups = groupQuestionsByInstruction(worksheet.questions);
  const answerColumns = distributeToColumns(worksheet.questions, columnCount);
  const showAnswers =
    !previewMode &&
    worksheet.questions.some(
      (question) =>
        Boolean(question.answer_latex) || hasAnswerDiagram(question.metadata),
    );
  const selectedQuestion = worksheet.questions.find((question) => question.id === selectedId) ?? null;
  const settingsQuestion = worksheet.questions.find((question) => question.id === settingsQuestionId) ?? null;
  const menuQuestion =
    contextMenu == null
      ? null
      : (worksheet.questions.find((question) => question.id === contextMenu.questionId) ?? null);
  const menuDifficulty = readQuestionDifficulty(menuQuestion ?? { generation_settings: {} }) ?? 0;
  const menuBusy = contextMenu != null && busyId === contextMenu.questionId;

  const patchWorksheet = (questions: WorksheetQuestion[]) => {
    onChange({ ...worksheet, questions });
  };

  const handleDragOver = (event: DragEvent, index: number) => {
    allowDrop(event);
    const rect = event.currentTarget.getBoundingClientRect();
    const insertAfter = event.clientY > rect.top + rect.height * 0.55;
    setDropIndex(insertAfter ? index + 1 : index);
  };

  const handleDrop = (event: DragEvent) => {
    event.preventDefault();
    if (dragIndex === null || dropIndex === null) return;
    patchWorksheet(insertAtIndex(worksheet.questions, dragIndex, dropIndex));
    setDragIndex(null);
    setDropIndex(null);
  };

  const handleSpacing = (questionId: string, delta: number) => {
    patchWorksheet(
      updateQuestion(worksheet.questions, questionId, (question) => ({
        ...question,
        spacing: clampSpacing(question.spacing + delta),
      })),
    );
    setContextMenu(null);
  };

  const handleRemove = (questionId: string) => {
    patchWorksheet(removeQuestion(worksheet.questions, questionId));
    setContextMenu(null);
    if (selectedId === questionId) setSelectedId(null);
  };

  if (variant === "page") {
    return (
      <section
        className="panel preview worksheet-page worksheet-page--print"
        id="worksheet-preview"
        aria-busy={loading}
      >
        <WorksheetPageHeader title={worksheet.title} headerInstruction={headerInstruction} />
        <div className="print-only worksheet-print-preview-shell is-worksheet-page">
          <WorksheetPrintMeasure worksheet={worksheet} columnCount={columnCount} />
        </div>
      </section>
    );
  }

  return (
    <section
      className={`panel preview worksheet-page${previewMode ? " is-preview-watermarked" : ""}`}
      id="worksheet-preview"
    >
      {previewMode ? <WorksheetWatermark /> : null}
      <WorksheetPageHeader title={worksheet.title} headerInstruction={headerInstruction} />

      <p className="interactive-hint interactive-only interactive-hint-desktop">
        Drag a question card to reorder. Right-click to make it easier or harder, or for settings, regenerate, or spacing. Press R to regenerate the selected question.
      </p>
      <p className="interactive-hint interactive-only interactive-hint-mobile">
        Tap a question to select it.
      </p>

      <div
        className="question-grid interactive-only"
        data-columns={columnCount}
        style={{
          gridTemplateColumns: `repeat(${columnCount}, minmax(0, 1fr))`,
        }}
        onDragOver={allowDrop}
        onDrop={handleDrop}
      >
        {instructionGroups.flatMap((group) => {
          const header =
            shouldShowSectionHeader(group.instruction, headerInstruction) && group.instruction ? (
              <div
                key={`section-${group.startIndex}`}
                className="worksheet-section-header"
              >
                <SectionInstruction content={group.instruction} />
              </div>
            ) : null;

          const items = group.questions.map((question, groupIndex) => {
            const index = group.startIndex + groupIndex;
            return (
              <QuestionItem
                key={question.id}
                question={question}
                number={index + 1}
                selected={selectedId === question.id}
                dropBefore={dropIndex === index}
                dropAfter={dropIndex === index + 1}
                dragging={dragIndex === index}
                onSelect={() => setSelectedId(question.id)}
                onContextMenu={(event) => {
                  event.preventDefault();
                  setSelectedId(question.id);
                  setContextMenu({
                    x: event.clientX,
                    y: event.clientY,
                    questionId: question.id,
                  });
                }}
                onDragStart={(event) => {
                  event.dataTransfer.effectAllowed = "move";
                  event.dataTransfer.setData("text/plain", question.id);
                  setDragIndex(index);
                }}
                onDragEnd={() => {
                  setDragIndex(null);
                  setDropIndex(null);
                }}
                onDragOver={(event) => handleDragOver(event, index)}
                onDrop={handleDrop}
              />
            );
          });

          return header ? [header, ...items] : items;
        })}
      </div>

      <div className="print-only worksheet-print-preview-shell">
        <WorksheetPrintMeasure worksheet={worksheet} columnCount={columnCount} />
      </div>

      {selectedQuestion && (
        <div className="selection-toolbar interactive-only">
          <span>Question {worksheet.questions.findIndex((q) => q.id === selectedQuestion.id) + 1}</span>
          <button type="button" onClick={() => setSettingsQuestionId(selectedQuestion.id)}>
            Edit settings
          </button>
          <button
            type="button"
            onClick={() =>
              void handleAdjustDifficulty(selectedQuestion.id, "easier")
            }
            disabled={
              busyId === selectedQuestion.id ||
              !canStepQuestionDifficulty(readQuestionDifficulty(selectedQuestion) ?? 0, "easier")
            }
          >
            Make easier
          </button>
          <button
            type="button"
            onClick={() =>
              void handleAdjustDifficulty(selectedQuestion.id, "harder")
            }
            disabled={
              busyId === selectedQuestion.id ||
              !canStepQuestionDifficulty(readQuestionDifficulty(selectedQuestion) ?? 0, "harder")
            }
          >
            Make harder
          </button>
          <button
            type="button"
            onClick={() => handleRegenerate(selectedQuestion.id)}
            disabled={busyId === selectedQuestion.id}
            title="Regenerate (R)"
          >
            Regenerate
          </button>
          <button type="button" onClick={() => handleSpacing(selectedQuestion.id, 0.25)}>
            More space
          </button>
          <button type="button" onClick={() => handleSpacing(selectedQuestion.id, -0.25)}>
            Less space
          </button>
          <button type="button" onClick={() => handleRemove(selectedQuestion.id)}>
            Remove
          </button>
        </div>
      )}

      {showAnswers && (
        <div className="answer-key page-break">
          <h3>Answer Key</h3>
          <div
            className="question-columns"
            data-columns={answerColumns.length}
            style={{ gridTemplateColumns: `repeat(${answerColumns.length}, minmax(0, 1fr))` }}
          >
            {answerColumns.map((columnQuestions, columnIndex) => (
              <ol
                key={`answer-column-${columnIndex}`}
                className="question-list answer-list"
                start={columnStartNumber(answerColumns, columnIndex)}
              >
                {columnQuestions.map((question) => {
                  const index = worksheet.questions.findIndex((entry) => entry.id === question.id);
                  const choices = getMultipleChoiceChoices(question.metadata);
                  const letter = choices ? correctChoiceLabel(choices) : null;
                  return (
                    <li key={`${question.id}-answer`} value={index + 1}>
                      {letter ? (
                        <span>
                          {letter}
                          {question.answer_latex ? (
                            <>
                              {") "}
                              <InlineLatex content={question.answer_latex} />
                            </>
                          ) : null}
                        </span>
                      ) : question.answer_latex ? (
                        <InlineLatex content={question.answer_latex} />
                      ) : hasAnswerDiagram(question.metadata) ? null : (
                        "—"
                      )}
                      <QuestionGraphFromMetadata metadata={question.metadata} variant="answer" />
                      <QuestionDiagramFromMetadata metadata={question.metadata} variant="answer" />
                    </li>
                  );
                })}
              </ol>
            ))}
          </div>
        </div>
      )}

      {contextMenu && (
        <QuestionContextMenu
          x={contextMenu.x}
          y={contextMenu.y}
          canMakeEasier={!menuBusy && canStepQuestionDifficulty(menuDifficulty, "easier")}
          canMakeHarder={!menuBusy && canStepQuestionDifficulty(menuDifficulty, "harder")}
          onClose={() => setContextMenu(null)}
          onMakeEasier={() => void handleAdjustDifficulty(contextMenu.questionId, "easier")}
          onMakeHarder={() => void handleAdjustDifficulty(contextMenu.questionId, "harder")}
          onEditSettings={() => {
            setSettingsQuestionId(contextMenu.questionId);
            setContextMenu(null);
          }}
          onRegenerate={() => handleRegenerate(contextMenu.questionId)}
          onIncreaseSpace={() => handleSpacing(contextMenu.questionId, 0.25)}
          onDecreaseSpace={() => handleSpacing(contextMenu.questionId, -0.25)}
          onRemove={() => handleRemove(contextMenu.questionId)}
        />
      )}

      <QuestionSettingsModal
        open={settingsQuestionId !== null}
        question={settingsQuestion}
        types={types}
        onClose={() => setSettingsQuestionId(null)}
        onSave={(updated) => {
          patchWorksheet(
            updateQuestion(worksheet.questions, updated.id, () => updated),
          );
        }}
      />
    </section>
  );
}
