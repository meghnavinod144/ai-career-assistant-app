import React from "react";

// The view behind the app: the same hills all day, in the light of this hour.
export default function Scene() {
  return (
    <div className="scene" aria-hidden="true">
      <svg viewBox="0 0 1440 520" preserveAspectRatio="xMidYMax slice">
        <path className="far" d="M0 250C120 190 210 170 330 205S520 120 660 110s210 90 330 85 190-90 300-75 110 50 150 60v340H0z" />
        <path className="mid" d="M0 330c130-50 240-70 370-30s230 30 360-20 250-40 370 5 220 35 340-15v250H0z" />
        <path className="near" d="M0 420c160-60 330-50 480-10s300 40 470-5 330-40 490 5v110H0z" />
      </svg>
    </div>
  );
}
