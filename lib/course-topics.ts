import { CURRICULUM } from "@/lib/curriculum";
import {
  INCORRECT_IMPLEMENTATION_TYPE_IDS,
  REQUIRES_DIAGRAM_TYPE_IDS,
} from "@/lib/diagram-readiness";
import { COURSES, GENERATOR_PATH } from "@/lib/landing";
import type { CurriculumLevel, CurriculumTopic } from "@/lib/types";

export type CourseLabel = (typeof COURSES)[number];

export type CourseTopicItem = {
  id: string;
  name: string;
  typeId: string;
};

export type CourseChapterSummary = {
  id: string;
  name: string;
  topics: CourseTopicItem[];
};

export type CourseTopicsSection = {
  course: CourseLabel;
  id: string;
  name: string;
  chapters: CourseChapterSummary[];
  topicCount: number;
};

export const COURSE_CURRICULUM_IDS: Readonly<Record<CourseLabel, string>> = {
  "Grade 6": "grade_6_math",
  "Pre-Algebra": "pre_algebra",
  "Algebra 1": "algebra_1",
  "Algebra 2": "algebra_2",
  Geometry: "geometry",
  Precalculus: "precalculus",
  Calculus: "calculus",
};

const NOT_READY_TYPE_IDS = new Set<string>([
  ...REQUIRES_DIAGRAM_TYPE_IDS,
  ...INCORRECT_IMPLEMENTATION_TYPE_IDS,
]);

function collectReadyLeafTopics(topics: CurriculumTopic[]): CourseTopicItem[] {
  const items: CourseTopicItem[] = [];
  for (const topic of topics) {
    if (topic.topics?.length) {
      items.push(...collectReadyLeafTopics(topic.topics));
      continue;
    }
    const typeId = topic.type_id?.trim();
    if (!typeId || NOT_READY_TYPE_IDS.has(typeId)) continue;
    items.push({
      id: topic.id,
      name: topic.name,
      typeId,
    });
  }
  return items;
}

export function getCourseTopics(
  course: CourseLabel,
  curriculum: readonly CurriculumLevel[] = CURRICULUM,
): CourseTopicsSection | null {
  const courseId = COURSE_CURRICULUM_IDS[course];
  const level = curriculum.find((item) => item.id === courseId);
  if (!level) return null;

  const chapters: CourseChapterSummary[] = [];
  let topicCount = 0;
  for (const chapter of level.topics) {
    const topics = collectReadyLeafTopics(chapter.topics ?? []);
    if (topics.length === 0) continue;
    topicCount += topics.length;
    chapters.push({
      id: chapter.id,
      name: chapter.name,
      topics,
    });
  }

  return {
    course,
    id: level.id,
    name: level.name,
    chapters,
    topicCount,
  };
}

export function courseTopicGeneratorHref(typeId: string, topicName: string): string {
  const params = new URLSearchParams({
    mode: "progressive",
    seed: typeId,
    title: topicName,
    auto: "1",
  });
  return `${GENERATOR_PATH}?${params.toString()}`;
}
