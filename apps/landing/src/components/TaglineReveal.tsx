'use client';

import { useLayoutEffect, useRef } from 'react';

/**
 * Tagline reveal: each word goes from a muted tone to the full text colour as it crosses a
 * trigger line in the middle of the viewport. One IntersectionObserver per word; the
 * observer disconnects after the word activates, so it never replays.
 */
export function TaglineReveal({ lines }: { lines: string[] }) {
  const ref = useRef<HTMLHeadingElement | null>(null);

  useLayoutEffect(() => {
    const root = ref.current;
    if (!root) return;
    const words = Array.from(root.querySelectorAll<HTMLSpanElement>('.tagline-word'));
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      words.forEach((word) => word.classList.add('is-active'));
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-active');
            observer.unobserve(entry.target);
          }
        }
      },
      { rootMargin: '-35% 0px -35% 0px', threshold: 0 },
    );
    words.forEach((word) => observer.observe(word));
    return () => observer.disconnect();
  }, []);

  return (
    <h2 ref={ref} className="heading-4 md:heading-2">
      {lines.map((line, lineIndex) => (
        <span key={lineIndex} className="block">
          {line.split(' ').map((word, wordIndex) => (
            <span key={wordIndex}>
              <span className="tagline-word inline-block">{word}</span>
              {wordIndex < line.split(' ').length - 1 ? ' ' : ''}
            </span>
          ))}
        </span>
      ))}
    </h2>
  );
}
