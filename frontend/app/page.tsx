// Placeholder landing page for the repository-foundation milestone.
// The real incident dashboard is built in a later frontend milestone,
// once the backend's incident/hypothesis endpoints (Phase 3) exist to
// call. This page only proves the Next.js app builds and serves.
export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-2 p-24">
      <h1 className="text-2xl font-medium">OpsPilot AI</h1>
      <p className="text-neutral-500">Frontend skeleton — dashboard coming in a later milestone.</p>
    </main>
  );
}
