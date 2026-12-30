"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { AuthControls } from "@/components/AuthControls";
import {
  courseTopicGeneratorHref,
  getCourseTopics,
  type CourseLabel,
} from "@/lib/course-topics";
import { COURSES, GENERATOR_PATH } from "@/lib/landing";
import { fetchEntitlement } from "@/lib/payment";

export function SiteHeader() {
  const pathname = usePathname();
  const onGenerate = pathname === GENERATOR_PATH || pathname.startsWith("/dev");
  const [entitled, setEntitled] = useState(false);
  const [authConfigured, setAuthConfigured] = useState(true);
  const [error, setError] = useState("");
  const [selectedCourse, setSelectedCourse] = useState<CourseLabel | null>(null);

  useEffect(() => {
    fetchEntitlement()
      .then((data) => {
        setAuthConfigured(data.authConfigured);
        setEntitled(data.entitled && data.reason !== "payments_disabled" && Boolean(data.status));
      })
      .catch(() => {
        setEntitled(false);
      });
  }, []);

  useEffect(() => {
    setSelectedCourse(null);
  }, [pathname]);

  useEffect(() => {
    if (!selectedCourse) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSelectedCourse(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedCourse]);

  const activeCourseTopics = useMemo(
    () => (selectedCourse ? getCourseTopics(selectedCourse) : null),
    [selectedCourse],
  );

  return (
    <header className="site-header">
      <div className="site-header-row">
        <div>
          <p className="site-wordmark">
            <Link href="/">GMath Worksheets — Grade 6 through Calculus</Link>
          </p>
          {onGenerate ? null : (
            <>
              <nav className="site-nav" aria-label="Primary">
                <Link className="header-cta" href={GENERATOR_PATH}>
                  Open generator/editor
                </Link>
              </nav>
              <ul className="landing-courses" aria-label="Courses">
                {COURSES.map((course) => {
                  const isSelected = selectedCourse === course;
                  return (
                    <li key={course}>
                      <button
                        type="button"
                        className={isSelected ? "course-pill is-active" : "course-pill"}
                        aria-expanded={isSelected}
                        aria-controls={isSelected ? "course-topics-panel" : undefined}
                        onClick={() =>
                          setSelectedCourse((current) => (current === course ? null : course))
                        }
                      >
                        {course}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>
        <div className="site-header-actions">
          <AuthControls
            entitled={entitled}
            authConfigured={authConfigured}
            onError={setError}
          />
        </div>
      </div>
      {!onGenerate && activeCourseTopics ? (
        <section
          id="course-topics-panel"
          className="course-topics-panel"
          aria-label={`${activeCourseTopics.name} topics`}
        >
          <div className="course-topics-header">
            <div>
              <h2 className="course-topics-title">{activeCourseTopics.name}</h2>
              <p className="course-topics-meta">
                {activeCourseTopics.chapters.length}{" "}
                {activeCourseTopics.chapters.length === 1 ? "chapter" : "chapters"} ·{" "}
                {activeCourseTopics.topicCount}{" "}
                {activeCourseTopics.topicCount === 1 ? "topic" : "topics"}
              </p>
            </div>
            <button
              type="button"
              className="course-topics-close"
              onClick={() => setSelectedCourse(null)}
              aria-label={`Close ${activeCourseTopics.name} topics`}
            >
              Close
            </button>
          </div>
          <div className="course-topics-grid">
            {activeCourseTopics.chapters.map((chapter) => (
              <div key={chapter.id} className="course-topics-chapter">
                <h3>{chapter.name}</h3>
                <ul>
                  {chapter.topics.map((topic) => (
                    <li key={topic.id}>
                      <Link
                        href={courseTopicGeneratorHref(topic.typeId, topic.name)}
                        onClick={() => setSelectedCourse(null)}
                      >
                        {topic.name}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      ) : null}
      {error && <p className="error">{error}</p>}
    </header>
  );
}
