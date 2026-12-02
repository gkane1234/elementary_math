"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthControls } from "@/components/AuthControls";
import { COURSES, GENERATOR_PATH } from "@/lib/landing";
import { fetchEntitlement } from "@/lib/payment";

export function SiteHeader() {
  const pathname = usePathname();
  const onGenerate = pathname === GENERATOR_PATH;
  const [entitled, setEntitled] = useState(false);
  const [authConfigured, setAuthConfigured] = useState(true);
  const [error, setError] = useState("");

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
              <ul className="landing-courses site-header-courses" aria-label="Courses">
                {COURSES.map((course) => (
                  <li key={course}>{course}</li>
                ))}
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
      {error && <p className="error">{error}</p>}
    </header>
  );
}
