import {useEffect, useState} from 'react';
import {RefreshCw, ShieldAlert} from 'lucide-react';

interface HealthPayload {
  status: string;
  service: string;
  database: string;
  simulation_mode: boolean;
  ussd_code: string;
  timestamp: string;
}

export default function App() {
  const [health, setHealth] = useState<HealthPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchHealth = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch('/api/health/');
      if (!response.ok) {
        throw new Error(`Backend responded with HTTP ${response.status}`);
      }
      const data: HealthPayload = await response.json();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : 'Unable to reach /api/health/');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchHealth();
  }, []);

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#0F172A] flex flex-col">
      <header className="bg-white border-b border-[#E2E8F0]">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between gap-8">
          <a href="/" className="text-lg font-bold tracking-tight text-[#0F172A] whitespace-nowrap shrink-0">
            MaraSafe Dispatch
          </a>

          <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-[#475569]">
            <a href="#workflow" className="hover:text-[#0F172A] transition-colors whitespace-nowrap shrink-0">
              USSD Workflow
            </a>
            <a href="#coverage" className="hover:text-[#0F172A] transition-colors whitespace-nowrap shrink-0">
              National Parks
            </a>
            <a href="#health" className="hover:text-[#0F172A] transition-colors whitespace-nowrap shrink-0">
              API Health
            </a>
          </nav>

          <div className="shrink-0">
            <button
              type="button"
              onClick={() => void fetchHealth()}
              className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-[#0F766E] hover:bg-[#115E59] rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
              Check Backend
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-12">
        <section className="grid lg:grid-cols-12 gap-8 items-stretch">
          <div className="lg:col-span-7 flex flex-col justify-center space-y-5">
            <p className="text-sm font-medium text-[#0F766E]">
              Kenya National Parks · Africa&apos;s Talking USSD &amp; SMS
            </p>
            <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-[#0F172A] [text-wrap:balance]">
              Emergency safari dispatch when mobile data drops
            </h1>
            <p className="text-base text-[#475569] leading-relaxed max-w-2xl">
              Safari driver-guides report vehicle breakdowns, medical emergencies, and gate delays over a 3-step USSD menu. Central Nairobi Operations receives instant SMS alerts with park gate coordinates and triages response live.
            </p>
            <div className="flex flex-wrap items-center gap-4 pt-2 text-sm text-[#475569]">
              <span>Phase 1 Skeleton Ready</span>
              <span aria-hidden="true">·</span>
              <span className="font-mono tabular-nums">Django + SQLite + React</span>
            </div>
          </div>

          <div id="health" className="lg:col-span-5 bg-white border border-[#E2E8F0] rounded-xl p-6 flex flex-col justify-between space-y-5">
            <div className="space-y-1">
              <h2 className="text-lg font-semibold text-[#0F172A]">Backend Health Probe</h2>
              <p className="text-sm text-[#475569]">
                Proxied via <code className="font-mono text-xs bg-[#F1F5F9] px-1.5 py-0.5 rounded">/api/health/</code> to Django on port 8000.
              </p>
            </div>

            {loading ? (
              <div className="py-6 text-sm text-[#64748B]">Checking Django &amp; SQLite status...</div>
            ) : error ? (
              <div className="p-4 rounded-lg bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] space-y-1">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <ShieldAlert className="w-4 h-4 shrink-0" />
                  <span>Backend Unavailable</span>
                </div>
                <p className="text-xs leading-relaxed">
                  {error}. Start Django in <code className="font-mono">backend/</code> with <code className="font-mono">python manage.py runserver 0.0.0.0:8000</code>.
                </p>
              </div>
            ) : health ? (
              <dl className="grid grid-cols-2 gap-4 text-sm border-t border-[#E2E8F0] pt-4">
                <div>
                  <dt className="text-xs text-[#64748B]">API Status</dt>
                  <dd className="font-semibold text-[#065F46] mt-0.5">{health.status.toUpperCase()}</dd>
                </div>
                <div>
                  <dt className="text-xs text-[#64748B]">Database</dt>
                  <dd className="font-mono tabular-nums text-[#0F172A] mt-0.5">{health.database}</dd>
                </div>
                <div>
                  <dt className="text-xs text-[#64748B]">USSD Code</dt>
                  <dd className="font-mono tabular-nums text-[#0F172A] mt-0.5">{health.ussd_code}</dd>
                </div>
                <div>
                  <dt className="text-xs text-[#64748B]">AT Mode</dt>
                  <dd className="font-medium text-[#0F172A] mt-0.5">
                    {health.simulation_mode ? 'Simulation' : 'Live AT Gateway'}
                  </dd>
                </div>
              </dl>
            ) : null}
          </div>
        </section>

        <section id="coverage" className="border-t border-[#E2E8F0] pt-8">
          <h2 className="text-lg font-semibold text-[#0F172A] mb-4">
            Phase 1 Monorepo Blueprint
          </h2>
          <div className="grid sm:grid-cols-3 gap-6">
            <div className="bg-white border border-[#E2E8F0] rounded-xl p-5 space-y-2">
              <p className="text-sm font-semibold text-[#0F172A]">01. Specification Suite</p>
              <p className="text-sm text-[#475569]">
                Five contracts in <code className="font-mono text-xs">docs/</code> covering architecture, SQLite schema, USSD webhook vs. JSON APIs, rules, and daylight styling.
              </p>
            </div>
            <div className="bg-white border border-[#E2E8F0] rounded-xl p-5 space-y-2">
              <p className="text-sm font-semibold text-[#0F172A]">02. Django + SQLite Backend</p>
              <p className="text-sm text-[#475569]">
                Ready in <code className="font-mono text-xs">backend/</code> with <code className="font-mono text-xs">ngrok</code>-friendly host &amp; CSRF configuration and <code className="font-mono text-xs">/api/health/</code>.
              </p>
            </div>
            <div className="bg-white border border-[#E2E8F0] rounded-xl p-5 space-y-2">
              <p className="text-sm font-semibold text-[#0F172A]">03. React Vite Frontend</p>
              <p className="text-sm text-[#475569]">
                Clean daylight theme in <code className="font-mono text-xs">frontend/</code> proxying <code className="font-mono text-xs">/api/*</code> to port <code className="font-mono text-xs">8000</code>.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
