/**
 * Decorative ambient background — two soft, slowly-drifting colour blobs plus
 * a faint dot grid. Used behind hero/landing sections (Home, Login) to add
 * depth to the near-black canvas without competing with content. Purely
 * decorative: aria-hidden, and respects prefers-reduced-motion via the
 * `animate-mesh-drift` keyframe, which Tailwind's reduced-motion override in
 * index.css already freezes.
 */
export default function GradientMesh({ className = '' }) {
  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}
    >
      <div className="glow-blob -left-24 -top-32 h-80 w-80 animate-mesh-drift bg-brand-primary/25" />
      <div
        className="glow-blob -right-20 top-10 h-72 w-72 animate-mesh-drift bg-brand-sky/20"
        style={{ animationDelay: '-9s' }}
      />
      <div className="bg-grid absolute inset-0 opacity-40 [mask-image:radial-gradient(ellipse_at_top,black,transparent_70%)]" />
    </div>
  );
}
