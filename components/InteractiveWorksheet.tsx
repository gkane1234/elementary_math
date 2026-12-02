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
import {
  useSetWorksheetQuestionScale,
  useWorksheetQuestionScale,
} from "@/components/WorksheetPageLayout";
import { columnStartNumber, distributeToColumns, insertAtIndex } from "@/lib/columns";
import {
  QUESTION_SCALE_OPTIONS,
  packWorksheetQuestions,
  parseQuestionScale,
} from "@/lib/worksheet-page-layout";
import { regenerateQuestion } from "@/lib/api";
import {
  adjustQuestionDifficulty,
  applyQuestionDifficulty,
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
   * `editor` is the generator surface: the letter print page, edited in place.
   * `page` is that same print page without editing controls (landing miniature).
   */
  variant?: "editor" | "page";
  onChange: (worksheet: WorksheetDraft) => void;
  onError?: (message: string) => void;
  /**
   * Change one question's difficulty on a read-only page (the landing example).
   * The generator uses the in-place edit path instead.
   */
  onQuestionDifficulty?: (questionId: string, difficulty: number) => void;
  /** Disables every difficulty pill while a sheet-wide update is in flight. */
  difficultyBusy?: boolean;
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

function SectionInstruction({ content }: { content: string }) {
  return (
    <p className="worksheet-section-instruction">
      <InstructionLatex content={content} />
    </p>
  );
}

function QuestionSizeControl() {
  const questionScale = useWorksheetQuestionScale();
  const setQuestionScale = useSetWorksheetQuestionScale();
  if (!setQuestionScale) return null;

  return (
    <label className="worksheet-page-size interactive-only">
      <span>Question size</span>
      <select
        aria-label="Question size"
        value={String(questionScale)}
        onChange={(event) => setQuestionScale(parseQuestionScale(event.target.value))}
      >
        {QUESTION_SCALE_OPTIONS.map((option) => (
          <option key={String(option.value)} value={String(option.value)}>
            {option.label}
          </option>
        ))}
      </select>
      <span className="worksheet-page-size-note">
        {questionScale < 0.999
          ? "Smaller questions share this line when they fit."
          : "Narrow questions share a line. Long prompts and diagrams keep the line."}
      </span>
    </label>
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

function rowGridStyle(count: number): { gridTemplateColumns: string } {
  return { gridTemplateColumns: `repeat(${Math.max(1, count)}, minmax(0, 1fr))` };
}

type PrintEditProps = {
  selectedId: string | null;
  dragIndex: number | null;
  dropIndex: number | null;
  busyId: string | null;
  onSelect: (questionId: string) => void;
  onContextMenu: (event: MouseEvent, questionId: string) => void;
  onDragStart: (event: DragEvent, index: number) => void;
  onDragEnd: () => void;
  onDragOver: (event: DragEvent, index: number) => void;
  onDrop: (event: DragEvent) => void;
  onSetDifficulty: (questionId: string, difficulty: number) => void;
};

/** Print rows shared by the generator page and the landing miniature. */
function WorksheetPrintMeasure({
  worksheet,
  columnCount,
  questionScale,
  edit = null,
  onSetDifficulty = null,
  difficultyBusy = false,
}: {
  worksheet: WorksheetDraft;
  columnCount: number;
  questionScale: number;
  /** When set, this print page is the surface being edited. */
  edit?: PrintEditProps | null;
  /** Difficulty changes when the page is not the full editor. */
  onSetDifficulty?: ((questionId: string, difficulty: number) => void) | null;
  difficultyBusy?: boolean;
}) {
  const headerInstruction = sharedHeaderInstruction(worksheet.questions);
  const instructionGroups = groupQuestionsByInstruction(worksheet.questions);

  return (
    <div className="instruction-groups worksheet-print-measure">
      {instructionGroups.map((group) => {
        const rows = packWorksheetQuestions(group.questions, { columnCount, questionScale });
        return (
          <div key={`print-group-${group.startIndex}`} className="instruction-group">
            {shouldShowSectionHeader(group.instruction, headerInstruction) && group.instruction && (
              <SectionInstruction content={group.instruction} />
            )}
            <div className="question-rows">
              {rows.map((row, rowIndex) => (
                <div
                  key={`print-row-${group.startIndex}-${rowIndex}`}
                  className="question-columns question-row"
                  data-columns={row.length}
                  style={rowGridStyle(row.length)}
                >
                  {row.map((question) => {
                    const index = worksheet.questions.findIndex((entry) => entry.id === question.id);
                    const choices = getMultipleChoiceChoices(question.metadata);
                    const difficulty = readQuestionDifficulty(question);
                    const setDifficulty = edit?.onSetDifficulty ?? onSetDifficulty;
                    const selected = edit?.selectedId === question.id;
                    const dragging = edit?.dragIndex === index;
                    const dropBefore = edit?.dropIndex === index;
                    const dropAfter = edit?.dropIndex === index + 1;
                    return (
                      <ol
                        key={`print-${question.id}`}
                        className="question-list"
                        start={index + 1}
                      >
                        <li
                          value={index + 1}
                          className={`worksheet-question${selected ? " is-selected" : ""}${dragging ? " is-dragging" : ""}${dropBefore ? " drop-before" : ""}${dropAfter ? " drop-after" : ""}`}
                          data-question-difficulty={difficulty == null ? "" : String(difficulty)}
                          style={{
                            marginBottom: `calc(${question.spacing * 2.25}rem * var(--ws-space-scale, 1))`,
                          }}
                          draggable={edit != null}
                          onClick={edit ? () => edit.onSelect(question.id) : undefined}
                          onContextMenu={
                            edit
                              ? (event) => {
                                  event.preventDefault();
                                  edit.onContextMenu(event, question.id);
                                }
                              : undefined
                          }
                          onDragStart={
                            edit
                              ? (event) => {
                                  const target = event.target;
                                  if (
                                    target instanceof Element &&
                                    target.closest(".question-difficulty-badge")
                                  ) {
                                    event.preventDefault();
                                    return;
                                  }
                                  event.dataTransfer.effectAllowed = "move";
                                  event.dataTransfer.setData("text/plain", question.id);
                                  edit.onDragStart(event, index);
                                }
                              : undefined
                          }
                          onDragEnd={edit ? () => edit.onDragEnd() : undefined}
                          onDragOver={edit ? (event) => edit.onDragOver(event, index) : undefined}
                          onDrop={edit ? (event) => edit.onDrop(event) : undefined}
                        >
                          <div className="question-prompt-row">
                            <QuestionDifficultyBadge
                              difficulty={difficulty}
                              busy={edit ? edit.busyId === question.id : difficultyBusy}
                              onChangeDifficulty={
                                setDifficulty
                                  ? (next) => setDifficulty(question.id, next)
                                  : undefined
                              }
                            />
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
                      </ol>
                    );
                  })}
                </div>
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
  onQuestionDifficulty,
  difficultyBusy = false,
}: InteractiveWorksheetProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [dropIndex, setDropIndex] = useState<number | null>(null);
  const [contextMenu, setContextMenu] = useState<ContextMenuState | null>(null);
  const [settingsQuestionId, setSettingsQuestionId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const questionScale = useWorksheetQuestionScale();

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
            generation_settings: next.generation_settings,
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

  const redrawAtDifficulty = useCallback(
    async (
      questionId: string,
      adjusted: { difficulty: number; settings: Record<string, unknown> } | null,
    ) => {
      if (!worksheet || !adjusted || busyId === questionId) return;
      const question = worksheet.questions.find((entry) => entry.id === questionId);
      if (!question) return;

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

  const handleAdjustDifficulty = useCallback(
    (questionId: string, direction: DifficultyDirection) => {
      if (!worksheet || busyId === questionId) return;
      const question = worksheet.questions.find((entry) => entry.id === questionId);
      if (!question) return;
      void redrawAtDifficulty(
        questionId,
        adjustQuestionDifficulty(question.generation_settings, direction),
      );
    },
    [worksheet, busyId, redrawAtDifficulty],
  );

  const handleSetDifficulty = useCallback(
    (questionId: string, difficulty: number) => {
      if (!worksheet || busyId === questionId) return;
      const question = worksheet.questions.find((entry) => entry.id === questionId);
      if (!question) return;
      void redrawAtDifficulty(
        questionId,
        applyQuestionDifficulty(question.generation_settings, difficulty),
      );
    },
    [worksheet, busyId, redrawAtDifficulty],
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
        className="panel preview worksheet-page worksheet-page--print"
        id="worksheet-preview"
        aria-busy={loading}
        data-question-scale={String(questionScale)}
      >
        {variant === "editor" ? <QuestionSizeControl /> : null}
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
        data-question-scale={String(questionScale)}
      >
        <WorksheetPageHeader title={worksheet.title} headerInstruction={headerInstruction} />
        <div className="print-only worksheet-print-preview-shell is-worksheet-page">
          <WorksheetPrintMeasure
            worksheet={worksheet}
            columnCount={columnCount}
            questionScale={questionScale}
            onSetDifficulty={onQuestionDifficulty}
            difficultyBusy={difficultyBusy}
          />
        </div>
      </section>
    );
  }

  const printEdit: PrintEditProps = {
    selectedId,
    dragIndex,
    dropIndex,
    busyId,
    onSelect: (questionId) => setSelectedId(questionId),
    onSetDifficulty: (questionId, difficulty) => handleSetDifficulty(questionId, difficulty),
    onContextMenu: (event, questionId) => {
      setSelectedId(questionId);
      setContextMenu({ x: event.clientX, y: event.clientY, questionId });
    },
    onDragStart: (_event, index) => setDragIndex(index),
    onDragEnd: () => {
      setDragIndex(null);
      setDropIndex(null);
    },
    onDragOver: (event, index) => handleDragOver(event, index),
    onDrop: handleDrop,
  };

  return (
    <section
      className={`panel preview worksheet-page worksheet-page--print${previewMode ? " is-preview-watermarked" : ""}`}
      id="worksheet-preview"
      data-question-scale={String(questionScale)}
      onDragOver={allowDrop}
      onDrop={handleDrop}
    >
      {previewMode ? <WorksheetWatermark /> : null}
      <QuestionSizeControl />
      <WorksheetPageHeader title={worksheet.title} headerInstruction={headerInstruction} />

      <div className="print-only worksheet-print-preview-shell is-worksheet-page is-editable-page">
        <WorksheetPrintMeasure
          worksheet={worksheet}
          columnCount={columnCount}
          questionScale={questionScale}
          edit={printEdit}
        />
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
