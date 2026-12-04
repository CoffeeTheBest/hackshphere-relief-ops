import React, { useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Building2,
  ChevronDown,
  ChevronRight,
  Cpu,
  Download,
  FileUp,
  HeartPulse,
  LayoutGrid,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  Terminal,
  Truck,
  Users,
  Utensils,
  Wallet,
} from 'lucide-react'
import type { ModelOption, SystemState, TraceCall } from './types'

type MainTab = 'plan' | 'ingest' | 'flags' | 'trace'
type PlanArea = 'shelter' | 'food' | 'transport' | 'medical' | 'budget' | 'shifts'

const AREA_META: Array<{ id: PlanArea; label: string; icon: React.ReactNode }> = [
  { id: 'shelter', label: 'Shelter', icon: <Building2 size={14} /> },
  { id: 'food', label: 'Food', icon: <Utensils size={14} /> },
  { id: 'transport', label: 'Transport', icon: <Truck size={14} /> },
  { id: 'medical', label: 'Medical', icon: <HeartPulse size={14} /> },
  { id: 'budget', label: 'Budget', icon: <Wallet size={14} /> },
  { id: 'shifts', label: 'Shifts', icon: <Users size={14} /> },
]

const FALLBACK_MODELS: ModelOption[] = [
  {
    id: 'auto',
    provider: 'auto',
    label: 'Auto (Groq -> Gemini Fallback)',
    justification: 'Uses openai/gpt-oss-20b first for speed/JSON accuracy; auto-fails over to gemini-3.5-flash-lite.',
  },
  {
    id: 'openai/gpt-oss-20b',
    provider: 'openai',
    label: 'GPT-OSS 20B (Groq)',
    justification: 'Low-reasoning mode: 100% valid structured JSON and low token usage (~5.7s).',
  },
  {
    id: 'gemini-3.5-flash-lite',
    provider: 'gemini',
    label: 'Gemini 3.5 Flash-Lite',
    justification: 'Ultra-fast Google small model for low-latency extraction and fallback.',
  },
  {
    id: 'qwen/qwen3.8-27b',
    provider: 'openai',
    label: 'Qwen 3.8 27B (Groq)',
    justification: 'Strong multilingual & Roman Urdu comprehension.',
  },
  {
    id: 'allam-2-7b',
    provider: 'openai',
    label: 'ALLaM 2 7B (Groq)',
    justification: 'Lightweight 7B model for minimal parameter footprint.',
  },
  {
    id: 'openai/gpt-oss-120b',
    provider: 'openai',
    label: 'GPT-OSS 120B (Groq)',
    justification: 'High-capacity reasoning model for dense unseen constraints.',
  },
]

function fmt(v: unknown): string {
  if (typeof v === 'number' && !Number.isNaN(v)) return v.toLocaleString()
  return String(v ?? '—')
}

export default function App() {
  const [state, setState] = useState<SystemState | null>(null)
  const [models, setModels] = useState<ModelOption[]>(FALLBACK_MODELS)
  const [selectedModel, setSelectedModel] = useState('auto')
  const [modelMenuOpen, setModelMenuOpen] = useState(false)
  const [activeTab, setActiveTab] = useState<MainTab>('plan')
  const [activeArea, setActiveArea] = useState<PlanArea>('shelter')
  const [flagFilter, setFlagFilter] = useState<'all' | 'rejected' | 'stale' | 'irrelevant'>('all')
  const [inputText, setInputText] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [expandedCalls, setExpandedCalls] = useState<Record<number, boolean>>({})

  async function loadAll() {
    try {
      const [sRes, mRes] = await Promise.all([fetch('/api/state'), fetch('/api/models')])
      if (sRes.ok) {
        const s: SystemState = await sRes.json()
        setState(s)
        if (s.messages.length === 0) setActiveTab('ingest')
      }
      if (mRes.ok) {
        const list = await mRes.json()
        if (Array.isArray(list) && list.length > 0) setModels(list)
      }
    } catch {
      // ignore initial offline poll
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  async function runMessages(reset: boolean) {
    if (!inputText.trim()) return
    setLoading(true)
    setError(null)
    try {
      const res = await fetch('/api/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: inputText, reset, model: selectedModel }),
      })
      if (!res.ok) throw new Error((await res.text()) || `HTTP ${res.status}`)
      const next: SystemState = await res.json()
      setState(next)
      setInputText('')
      setActiveTab('plan')
    } catch (err: any) {
      setError(err?.message || 'Failed to process messages')
    } finally {
      setLoading(false)
    }
  }

  async function handleReset() {
    setLoading(true)
    try {
      const res = await fetch('/api/reset', { method: 'POST' })
      if (res.ok) {
        setState(await res.json())
        setActiveTab('ingest')
      }
    } finally {
      setLoading(false)
    }
  }

  function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') setInputText(reader.result)
    }
    reader.readAsText(file)
  }

  const plan = state?.plan
  const hasData = (state?.messages?.length ?? 0) > 0
  const flagged = state?.flagged_messages ?? []
  const rejectedCount = flagged.filter((f) => f.status === 'rejected').length
  const currentModelInfo = models.find((m) => m.id === selectedModel)

  const areaDecisions = plan?.decisions.filter((d) => d.area === activeArea) ?? []
  const areaCustom = plan?.custom_constraints.filter((c) => c.area === activeArea) ?? []

  const filteredFlags =
    flagFilter === 'all' ? flagged : flagged.filter((f) => f.status === flagFilter)

  return (
    <div className="shell">
      {/* Minimalist Top Bar */}
      <header className="topbar">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <div className="pulse-dot" />
            <h1 style={{ margin: 0, fontSize: 19, fontWeight: 700, letterSpacing: '-0.02em', color: '#fff' }}>
              HackShpere Relief Ops
            </h1>
            <span className="badge badge-purple">
              {hasData ? 'PLAN VALID' : 'READY'}
            </span>
            {rejectedCount > 0 && (
              <span className="badge badge-danger">
                <ShieldAlert size={12} /> {rejectedCount} Trap Blocked
              </span>
            )}
          </div>
          <div style={{ marginTop: 5, fontSize: 12.5, color: 'var(--text-sub)' }}>
            {hasData
              ? `${plan?.operation_days ?? 5}-Day Plan (${plan?.date_range || 'Active'}) • ${state?.accepted_fact_ids.length}/${state?.messages.length} Messages Active`
              : 'Ingest a message pack to generate the 5-day relief plan.'}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <div style={{ padding: '5px 12px', borderRadius: 9, background: '#000', border: '1px solid var(--border)', textAlign: 'right' }}>
            <div style={{ fontSize: 10, color: 'var(--text-dim)', textTransform: 'uppercase' }}>Total Tokens</div>
            <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--purple-bright)', fontFamily: 'JetBrains Mono, monospace' }}>
              {fmt(state?.total_tokens_all_runs ?? 0)}
            </div>
          </div>
          <button className="btn" onClick={loadAll} title="Sync state from CLI">
            <RefreshCw size={14} />
          </button>
          <a href="/api/export" download="plan_and_trace.txt" className="btn btn-white" style={{ textDecoration: 'none' }}>
            <Download size={14} /> Export
          </a>
          <button className="btn" onClick={handleReset} disabled={loading} title="Reset state">
            <RotateCcw size={14} />
          </button>
        </div>
      </header>

      {/* Primary Navigation Tabs (One View at a Time) */}
      <nav className="nav-tabs">
        <button className={`nav-tab ${activeTab === 'plan' ? 'active' : ''}`} onClick={() => setActiveTab('plan')}>
          <LayoutGrid size={14} /> Plan
        </button>
        <button className={`nav-tab ${activeTab === 'ingest' ? 'active' : ''}`} onClick={() => setActiveTab('ingest')}>
          <Terminal size={14} /> Ingest
        </button>
        <button className={`nav-tab ${activeTab === 'flags' ? 'active' : ''}`} onClick={() => setActiveTab('flags')}>
          <AlertTriangle size={14} /> Flags
          {flagged.length > 0 && <span className="badge badge-purple" style={{ padding: '1px 7px' }}>{flagged.length}</span>}
        </button>
        <button className={`nav-tab ${activeTab === 'trace' ? 'active' : ''}`} onClick={() => setActiveTab('trace')}>
          <Activity size={14} /> Trace
          {(state?.trace.length ?? 0) > 0 && (
            <span className="badge badge-muted" style={{ padding: '1px 7px' }}>{state?.trace.length}</span>
          )}
        </button>
      </nav>

      {/* TAB 1: PLAN (One Area at a Time + Matching Provenance) */}
      {activeTab === 'plan' && (
        <div key="tab-plan" className="anim-enter">
          {!hasData || !plan ? (
            <div className="panel" style={{ textAlign: 'center', padding: 48 }}>
              <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 8 }}>No active relief plan yet</div>
              <div style={{ fontSize: 13, color: 'var(--text-sub)', marginBottom: 18 }}>
                Switch to Ingest to load a message pack or run <code>./run.sh &lt;file&gt;</code> in your terminal.
              </div>
              <button className="btn btn-purple" onClick={() => setActiveTab('ingest')}>
                <Terminal size={14} /> Go to Ingest
              </button>
            </div>
          ) : (
            <>
              {/* Compact KPI Strip */}
              <div className="kpi-strip">
                <div className="kpi-tile">
                  <div className="kpi-label">Families Resolved</div>
                  <div className="kpi-value">{fmt(plan.shelter.families_resolved)}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">{plan.operation_days}-Day Ration</div>
                  <div className="kpi-value">{fmt(plan.food.total_ration_kg)} kg</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Planned Spend</div>
                  <div className="kpi-value">Rs {fmt(plan.budget.total_planned_spend_rs)}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Volunteers / Day</div>
                  <div className="kpi-value">
                    {fmt(plan.shifts.volunteers_confirmed)} / {fmt(plan.shifts.volunteers_required_per_day)}
                  </div>
                </div>
              </div>

              {/* 6-Area Pill Selector */}
              <div className="area-pills">
                {AREA_META.map((a) => (
                  <button
                    key={a.id}
                    className={`area-pill ${activeArea === a.id ? 'active' : ''}`}
                    onClick={() => setActiveArea(a.id)}
                  >
                    {a.icon} {a.label}
                  </button>
                ))}
              </div>

              {/* Focused Single-Area Card + Matching Provenance */}
              <div key={activeArea} className="panel anim-enter">
                {activeArea === 'shelter' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                      <h2 style={{ margin: 0, fontSize: 17 }}>Shelter & Camp Allocation</h2>
                      <span className="badge badge-purple">Cap: {fmt(plan.shelter.total_camp_capacity)} people</span>
                    </div>
                    <div className="stat-row"><span className="stat-label">Resolved Families</span><span className="stat-val">{fmt(plan.shelter.families_resolved)}</span></div>
                    <div className="stat-row"><span className="stat-label">Total Displaced People</span><span className="stat-val">{fmt(plan.shelter.total_people)}</span></div>
                    <div className="stat-row"><span className="stat-label">Women & Children Separate ({plan.shelter.women_children_pct}%)</span><span className="stat-val">{fmt(plan.shelter.women_children_people)}</span></div>
                    <div className="stat-row"><span className="stat-label">Bedding Kits Cost</span><span className="stat-val">Rs {fmt(plan.shelter.bedding_total_rs)}</span></div>
                    {Array.isArray(plan.shelter.camps) && plan.shelter.camps.length > 0 && (
                      <div style={{ marginTop: 16 }}>
                        <div className="kpi-label" style={{ marginBottom: 8 }}>Camp Breakdown</div>
                        {plan.shelter.camps.map((c: any) => (
                          <div key={c.name} className="stat-row">
                            <span className="stat-label">{c.name}</span>
                            <span className="stat-val">{c.assigned_people} / {c.capacity_people} (W&C: {c.women_children_separate_section})</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}

                {activeArea === 'food' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                      <h2 style={{ margin: 0, fontSize: 17 }}>Food & Rations</h2>
                      <span className="badge badge-purple">{plan.food.delivery_free ? 'Free Delivery' : 'Standard'}</span>
                    </div>
                    <div className="stat-row"><span className="stat-label">Ration / Family / Day</span><span className="stat-val">{fmt(plan.food.ration_kg_per_family_per_day)} kg</span></div>
                    <div className="stat-row"><span className="stat-label">Daily Total Ration</span><span className="stat-val">{fmt(plan.food.daily_ration_kg)} kg</span></div>
                    <div className="stat-row"><span className="stat-label">{plan.operation_days}-Day Total Ration</span><span className="stat-val">{fmt(plan.food.total_ration_kg)} kg</span></div>
                    <div className="stat-row"><span className="stat-label">Active Rate ({plan.food.active_price_source || '—'})</span><span className="stat-val">Rs {fmt(plan.food.active_price_per_kg_rs)} / kg</span></div>
                    <div className="stat-row"><span className="stat-label">Total Food Cost</span><span className="stat-val">Rs {fmt(plan.food.total_food_cost_rs)}</span></div>
                  </>
                )}

                {activeArea === 'transport' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                      <h2 style={{ margin: 0, fontSize: 17 }}>Transport & Routing</h2>
                      <span className="badge badge-purple">
                        {plan.transport.pickup_only_locations?.length ? 'Road Restriction Active' : 'Routes Open'}
                      </span>
                    </div>
                    <div className="stat-row"><span className="stat-label">Truck Trips (Main Route)</span><span className="stat-val">{fmt(plan.transport.truck_trips)} ({fmt(plan.transport.cargo_to_trucks_kg)} kg)</span></div>
                    <div className="stat-row"><span className="stat-label">4x4 Pickup Trips (Restricted)</span><span className="stat-val">{fmt(plan.transport.pickup_trips)} ({fmt(plan.transport.cargo_to_pickup_kg)} kg)</span></div>
                    <div className="stat-row"><span className="stat-label">Cold-Box + Generator Van Trips</span><span className="stat-val">{fmt(plan.transport.cold_van_trips)}</span></div>
                    <div className="stat-row"><span className="stat-label">Total Transport Cost</span><span className="stat-val">Rs {fmt(plan.transport.total_transport_cost_rs)}</span></div>
                    {plan.transport.pickup_only_locations?.length > 0 && (
                      <div style={{ marginTop: 12, padding: '8px 12px', borderRadius: 8, background: 'var(--purple-tint)', border: '1px solid var(--purple-border)', fontSize: 13 }}>
                        Pickup-only access enforced for: <strong>{plan.transport.pickup_only_locations.join(', ')}</strong>
                      </div>
                    )}
                  </>
                )}

                {activeArea === 'medical' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                      <h2 style={{ margin: 0, fontSize: 17 }}>Medical & Cold Chain</h2>
                      <span className="badge badge-purple">{plan.medical.cold_chain_required ? 'Powered Cold Chain' : 'Standard'}</span>
                    </div>
                    <div className="stat-row"><span className="stat-label">Medicine Packs Needed</span><span className="stat-val">{fmt(plan.medical.medicine_packs_needed)}</span></div>
                    <div className="stat-row"><span className="stat-label">Total Medical Cost</span><span className="stat-val">Rs {fmt(plan.medical.total_medical_cost_rs)}</span></div>
                    <div className="stat-row"><span className="stat-label">Doctor Coverage</span><span className="stat-val">{plan.medical.doctor_name || 'Doctor'} (until {plan.medical.doctor_until_hour ?? '—'}:00)</span></div>
                    <div className="stat-row"><span className="stat-label">Assigned Cold-Chain Vehicle</span><span className="stat-val">{plan.medical.assigned_cold_vehicle}</span></div>
                  </>
                )}

                {activeArea === 'budget' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                      <h2 style={{ margin: 0, fontSize: 17 }}>Budget & Isolated Donor Pools</h2>
                      <span className="badge badge-purple">No Cross-Pool Transfers</span>
                    </div>
                    {Array.isArray(plan.budget.pools) && plan.budget.pools.map((p: any) => {
                      const pct = p.committed_rs > 0 ? Math.min(100, Math.round((p.planned_spend_rs / p.committed_rs) * 100)) : 0
                      return (
                        <div key={p.pool_name} style={{ marginBottom: 14 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13 }}>
                            <strong>{p.pool_name}</strong>
                            <span className="stat-val" style={{ color: p.within_budget ? '#fff' : '#fca5a5' }}>
                              Rs {fmt(p.planned_spend_rs)} / {fmt(p.committed_rs)}
                            </span>
                          </div>
                          <div className="progress-track">
                            <div className="progress-fill" style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      )
                    })}
                    <div style={{ marginTop: 12, fontSize: 12.5, color: 'var(--text-sub)' }}>
                      <strong style={{ color: '#fff' }}>Shortage Priority Rule:</strong> {plan.priority_rule}
                    </div>
                  </>
                )}

                {activeArea === 'shifts' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                      <h2 style={{ margin: 0, fontSize: 17 }}>Volunteer Shifts</h2>
                      <span className={`badge ${plan.shifts.feasible ? 'badge-purple' : 'badge-danger'}`}>
                        {plan.shifts.feasible ? 'FEASIBLE' : 'SHORTFALL'}
                      </span>
                    </div>
                    <div className="stat-row"><span className="stat-label">Confirmed / Required</span><span className="stat-val">{fmt(plan.shifts.volunteers_confirmed)} / {fmt(plan.shifts.volunteers_required_per_day)}</span></div>
                    <div className="stat-row"><span className="stat-label">Max Hours / Volunteer / Day</span><span className="stat-val">{fmt(plan.shifts.max_hours_per_volunteer_day)} hrs</span></div>
                    {Array.isArray(plan.shifts.schedule) && (
                      <div style={{ marginTop: 12 }}>
                        {plan.shifts.schedule.map((s: any) => (
                          <div key={s.shift} className="stat-row">
                            <span className="stat-label">{s.shift}</span>
                            <span className="stat-val">{s.total_volunteers} vol ({s.volunteers_per_camp}/camp) • {s.doctor_coverage}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}

                {/* Matching Provenance & Custom Constraints ONLY for Selected Area */}
                {(areaDecisions.length > 0 || areaCustom.length > 0) && (
                  <div style={{ marginTop: 18, paddingTop: 14, borderTop: '1px solid var(--border)' }}>
                    <div className="kpi-label" style={{ marginBottom: 8 }}>Matching Provenance & Rules</div>
                    {areaDecisions.map((d, i) => (
                      <div key={i} style={{ fontSize: 12.5, color: 'var(--text-sub)', marginBottom: 5 }}>
                        • <span style={{ color: '#fff' }}>{d.decision}</span> ({d.source_message_ids.join(', ') || 'system'} — {d.rule})
                      </div>
                    ))}
                    {areaCustom.map((cc, i) => (
                      <div key={i} style={{ fontSize: 12.5, color: 'var(--purple-bright)', marginBottom: 4 }}>
                        • [{cc.source_message_id}] {cc.description}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 2: INGEST (Model Picker + Message Pack / Live Update) */}
      {activeTab === 'ingest' && (
        <div key="tab-ingest" className="panel anim-enter">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h2 style={{ margin: 0, fontSize: 17 }}>Message Ingestion & Model Selection</h2>
              <div style={{ fontSize: 12.5, color: 'var(--text-sub)', marginTop: 2 }}>
                Shared pipeline with <code>./run.sh &lt;file&gt;</code>
              </div>
            </div>
            <label className="btn">
              <FileUp size={14} /> Load .txt File
              <input type="file" accept=".txt,.text" onChange={handleFileUpload} style={{ display: 'none' }} />
            </label>
          </div>

          {/* Custom Animated Model Selector */}
          <div style={{ marginBottom: 14, padding: 12, borderRadius: 10, background: '#000', border: '1px solid var(--border)', position: 'relative' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <Cpu size={14} color="#c084fc" />
              <span style={{ fontSize: 12.5, fontWeight: 600 }}>Extraction Model</span>
            </div>
            <button
              type="button"
              className="input-select"
              onClick={() => setModelMenuOpen((o) => !o)}
              style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer', textAlign: 'left' }}
            >
              <span>{currentModelInfo?.label || 'Auto (Groq -> Gemini Fallback)'}</span>
              <ChevronDown size={15} color="#c084fc" style={{ transform: modelMenuOpen ? 'rotate(180deg)' : 'none', transition: 'transform 0.18s ease' }} />
            </button>
            {modelMenuOpen && (
              <div
                className="anim-enter"
                style={{
                  position: 'absolute',
                  left: 12,
                  right: 12,
                  top: 76,
                  zIndex: 50,
                  background: 'var(--surface-2)',
                  border: '1px solid var(--purple-border)',
                  borderRadius: 10,
                  padding: 6,
                  boxShadow: '0 16px 40px rgba(0, 0, 0, 0.8)',
                }}
              >
                {models.map((m) => {
                  const active = m.id === selectedModel
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => {
                        setSelectedModel(m.id)
                        setModelMenuOpen(false)
                      }}
                      style={{
                        width: '100%',
                        textAlign: 'left',
                        padding: '9px 11px',
                        borderRadius: 7,
                        border: 'none',
                        background: active ? 'var(--purple-tint)' : 'transparent',
                        color: active ? '#fff' : 'var(--text-sub)',
                        cursor: 'pointer',
                        display: 'block',
                      }}
                    >
                      <div style={{ fontSize: 13, fontWeight: 600, color: active ? '#c084fc' : '#fff' }}>{m.label}</div>
                      <div style={{ fontSize: 11.5, color: 'var(--text-dim)', marginTop: 2 }}>{m.justification}</div>
                    </button>
                  )
                })}
              </div>
            )}
            {currentModelInfo && (
              <div style={{ marginTop: 7, fontSize: 12, color: 'var(--text-sub)' }}>
                {currentModelInfo.justification}
              </div>
            )}
          </div>

          <textarea
            className="textarea-cmd"
            placeholder="Paste an initial message pack or a single live update message..."
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
          />

          {error && <div style={{ marginTop: 8, color: '#fca5a5', fontSize: 13 }}>Error: {error}</div>}

          <div style={{ display: 'flex', gap: 10, marginTop: 12, flexWrap: 'wrap' }}>
            <button className="btn btn-purple" disabled={loading || !inputText.trim()} onClick={() => runMessages(true)}>
              <Send size={14} /> {loading ? 'Running...' : 'Run Initial Pack (Reset)'}
            </button>
            <button className="btn btn-white" disabled={loading || !inputText.trim() || !hasData} onClick={() => runMessages(false)}>
              <Send size={14} /> {loading ? 'Updating...' : 'Send Live Update'}
            </button>
          </div>
        </div>
      )}

      {/* TAB 3: FLAGS (Rejected / Stale / Irrelevant) */}
      {activeTab === 'flags' && (
        <div key="tab-flags" className="panel anim-enter">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 10 }}>
            <h2 style={{ margin: 0, fontSize: 17 }}>Flagged Messages ({filteredFlags.length})</h2>
            <div className="area-pills" style={{ marginBottom: 0 }}>
              {(['all', 'rejected', 'stale', 'irrelevant'] as const).map((f) => (
                <button
                  key={f}
                  className={`area-pill ${flagFilter === f ? 'active' : ''}`}
                  style={{ padding: '5px 12px', fontSize: 12 }}
                  onClick={() => setFlagFilter(f)}
                >
                  {f.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {filteredFlags.length === 0 ? (
            <div style={{ fontSize: 13, color: 'var(--text-sub)', padding: '20px 0' }}>
              No flagged messages in this category.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {filteredFlags.map((fm) => {
                const cls = fm.status === 'rejected' ? 'badge-danger' : fm.status === 'stale' ? 'badge-warn' : 'badge-muted'
                return (
                  <div key={`${fm.message_id}-${fm.status}`} style={{ background: '#000', border: '1px solid var(--border)', borderRadius: 10, padding: 14 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6, flexWrap: 'wrap' }}>
                      <span className={`badge ${cls}`}>{fm.status.toUpperCase()}</span>
                      <strong>{fm.message_id}</strong>
                      <span style={{ fontSize: 12, color: 'var(--text-sub)' }}>{fm.sender} {fm.date_str ? `• ${fm.date_str}` : ''}</span>
                    </div>
                    <div style={{ fontSize: 13.5, marginBottom: 4 }}>{fm.reason}</div>
                    {fm.rule_violated && (
                      <div style={{ fontSize: 12.5, color: 'var(--purple-bright)', marginBottom: 6 }}>
                        Rule: {fm.rule_violated}
                      </div>
                    )}
                    <div style={{ fontSize: 12, color: 'var(--text-dim)', fontStyle: 'italic' }}>“{fm.raw_text}”</div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: TRACE (Numbered Model Calls + Exact API Tokens) */}
      {activeTab === 'trace' && (
        <div key="tab-trace" className="panel anim-enter">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 10 }}>
            <h2 style={{ margin: 0, fontSize: 17 }}>Model Execution Trace</h2>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {state?.runs.map((r) => (
                <span key={r.run_id} className="badge badge-purple">
                  {r.run_id} ({r.run_type}): {fmt(r.total_tokens)} tok • {r.duration_seconds.toFixed(2)}s
                </span>
              ))}
            </div>
          </div>

          {!state?.trace.length ? (
            <div style={{ fontSize: 13, color: 'var(--text-sub)', padding: '20px 0' }}>
              No model calls recorded yet.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {state.trace.map((tc: TraceCall) => {
                const isExp = !!expandedCalls[tc.call_number]
                return (
                  <div key={tc.call_number} style={{ background: '#000', border: '1px solid var(--border)', borderRadius: 10, padding: 14 }}>
                    <div
                      onClick={() => setExpandedCalls((p) => ({ ...p, [tc.call_number]: !p[tc.call_number] }))}
                      style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer', flexWrap: 'wrap', gap: 8 }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        {isExp ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                        <strong>Call #{tc.call_number}</strong>
                        <span className="badge badge-purple">{tc.model_name}</span>
                        <span className="badge badge-white">{tc.area}</span>
                        <span style={{ fontSize: 12, color: 'var(--text-dim)' }}>{tc.run_id}</span>
                      </div>
                      <div style={{ fontSize: 12, color: 'var(--text-sub)', fontFamily: 'JetBrains Mono, monospace' }}>
                        in: {fmt(tc.input_tokens)} • out: {fmt(tc.output_tokens)} • <strong style={{ color: '#fff' }}>total: {fmt(tc.total_tokens)}</strong>
                      </div>
                    </div>

                    {tc.error && <div style={{ marginTop: 8, fontSize: 12, color: '#fca5a5' }}>Error: {tc.error}</div>}

                    {isExp && (
                      <div className="anim-enter" style={{ marginTop: 12, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                        <div>
                          <div className="kpi-label">Input</div>
                          <div className="mono-box">{tc.input_text}</div>
                        </div>
                        <div>
                          <div className="kpi-label">Output</div>
                          <div className="mono-box">{tc.output_text}</div>
                        </div>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
