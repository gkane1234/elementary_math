import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  COURSE_CURRICULUM_IDS,
  courseTopicGeneratorHref,
  getCourseTopics,
} from "./course-topics";
import {
  INCORRECT_IMPLEMENTATION_TYPE_IDS,
  REQUIRES_DIAGRAM_TYPE_IDS,
} from "./diagram-readiness";
import { COURSES } from "./landing";

describe("course topics for header pills", () => {
  it("resolves chapters and ready topics for every header course pill", () => {
    for (const course of COURSES) {
      assert.ok(COURSE_CURRICULUM_IDS[course], `expected curriculum id for ${course}`);
      const section = getCourseTopics(course);
      assert.ok(section, `expected section for ${course}`);
      assert.equal(section.course, course);
      assert.ok(section.chapters.length > 0, `expected chapters for ${course}`);
      assert.ok(section.topicCount > 0, `expected topics for ${course}`);

      const counted = section.chapters.reduce((sum, chapter) => sum + chapter.topics.length, 0);
      assert.equal(section.topicCount, counted);

      for (const chapter of section.chapters) {
        assert.ok(chapter.topics.length > 0, `expected topics in ${course} / ${chapter.name}`);
        for (const topic of chapter.topics) {
          assert.equal(REQUIRES_DIAGRAM_TYPE_IDS.has(topic.typeId), false);
          assert.equal(INCORRECT_IMPLEMENTATION_TYPE_IDS.has(topic.typeId), false);
        }
      }
    }
  });

  it("builds a progressive generator link for a clicked topic", () => {
    const href = courseTopicGeneratorHref("g6_introduction_to_ratios", "Introduction to ratios");
    assert.ok(href.startsWith("/generate?"));
    const params = new URLSearchParams(href.slice(href.indexOf("?") + 1));
    assert.equal(params.get("mode"), "progressive");
    assert.equal(params.get("seed"), "g6_introduction_to_ratios");
    assert.equal(params.get("title"), "Introduction to ratios");
    assert.equal(params.get("auto"), "1");
  });
});
