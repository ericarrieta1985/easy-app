import { Dashboard } from "@/components/Dashboard";

export default function HomePage() {
  return (
    <main className="min-h-screen px-4 py-8 sm:px-6 lg:px-8">
      <div className="mx-auto mb-8 max-w-7xl">
        <p className="text-sm font-medium uppercase tracking-wide text-brand-700">Easy App</p>
        <h1 className="mt-2 text-3xl font-semibold text-slate-900 sm:text-4xl">
          Application Review Dashboard
        </h1>
        <p className="mt-3 max-w-3xl text-base text-slate-600">
          Upload your STD 678 application and the target duty statement. Easy App identifies skill
          gaps, suggests ways to better explain your experience, and creates a printable review
          document with professionalization tips.
        </p>
      </div>
      <Dashboard />
    </main>
  );
}
