import React from "react";

/** AgriSense logo mark (a single leaf), drawn with currentColor. */
const LeafMark: React.FC<{ size?: number }> = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path
      d="M5 19c0-8 5.5-13 15-14-.6 9.6-5.6 15-14 15"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <path d="M5 19c3-4 6-6.5 10-8.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
  </svg>
);

export default LeafMark;
