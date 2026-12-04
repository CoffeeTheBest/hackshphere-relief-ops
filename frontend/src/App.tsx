import React, { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Download,
  FileUp,
  HeartPulse,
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
import type { SystemState, TraceCall } from './types'

function fmtNum(v: unknown): string {
  if (typeof v === 'number' && !Number.isNaN(v)) return v.toLocaleString()
  return String(v ?? '—')
}

export default function App() {
  const [state, setState] = useState<SystemState | null>(null)
  const [inputText, setInputText] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [traceOpen, setTraceOpen] = useState(true)
  const [expandedCalls, setExpandedCalls] = useState<Record<number, boolean>>({})

  async function fetchState() {
    try {
      const res = await fetch('/api/state')
      if (res.ok) {
        setState(await res.json())
      }
    } catch {
      // ignore initial offline poll
    }
  }

  useEffect(() => {
    fetchState()
  }, [])

  async function runMessages(reset: boolean) {
    if (!inputText.trim()) return
    setLoading(true)
    setError(null)
    try {
      const res = await fetch('/api/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: inputText, reset }),
      })
      if (!res.ok) {
        const msg = await res.text()
        throw new Error(msg || `HTTP ${res.status}`)
      }
      const next: SystemState = await res.json()
      setState(next)
      setInputText('')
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
      if (res.ok) setState(await res.json())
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

  function toggleCall(callNum: number) {
    setExpandedCalls((prev) => ({ ...prev, [callNum]: !prev[callNum] }))
  }

  const plan = state?.plan
  const hasData = (state?.messages?.length ?? 0) > 0
  const rejectedCount =
    state?.flagged_messages?.filter((m) => m.status === 'rejected').length ?? 0

  return (
    <div className="cmd-container">
      {/* Header Command Bar */}
      <header className="cmd-header">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <h1 style={{ margin: 0, fontSize: 20, fontWeight: 700, letterSpacing: '-0.02em' }}>
              HackShpere Relief Command Center
            </h1>
            <span className="badge badge-emerald">
              <CheckCircle2 size={13} />
              {hasData ? 'PLAN VALID' : 'READY'}
            </span>
            {rejectedCount > 0 && (
              <span className="badge badge-rose">
                <ShieldAlert size={13} />
                {rejectedCount} Trap/Rule Violation{rejectedCount > 1 ? 's' : ''} Blocked
              </span>
            )}
          </div>
          <div style={{ marginTop: 6, fontSize: 13, color: 'var(--text-secondary)' }}>
            {hasData
              ? `${plan?.operation_days ?? 5}-Day Operation (${plan?.date_range || 'Active'}) • ${state?.messages.length} Messages Ingested • ${state?.accepted_fact_ids.length} Accepted`
              : 'Load a message pack file or paste messages below to generate the 5-day relief plan.'}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <div
            style={{
              background: 'var(--bg-base)',
              border: '1px solid var(--border)',
              borderRadius: 10,
              padding: '6px 14px',
              textAlign: 'right',
            }}
          >
            <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
              Total Tokens (API Reported)
            </div>
            <div style={{ fontSize: 17, fontWeight: 700, color: '#38bdf8', fontVariantNumeric: 'tabular-nums' }}>
              {fmtNum(state?.total_tokens_all_runs ?? 0)}
            </div>
          </div>

          <button className="btn" onClick={fetchState} title="Refresh state from CLI runs">
            <RefreshCw size={14} /> Refresh
          </button>
          <a href="/api/export" download="plan_and_trace.txt" className="btn btn-primary" style={{ textDecoration: 'none' }}>
            <Download size={14} /> Export Plan & Trace
          </a>
          <button className="btn btn-danger" onClick={handleReset} disabled={loading}>
            <RotateCcw size={14} /> Reset
          </button>
        </div>
      </header>

      {/* Message Ingestion & Live Update Console */}
      <section className="cmd-card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Terminal size={16} color="#38bdf8" />
            <strong style={{ fontSize: 14 }}>Message Pack & Live Update Console</strong>
            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
              Same pipeline as <code>./run.sh &lt;file&gt;</code>
            </span>
          </div>
          <label className="btn" style={{ padding: '5px 11px', fontSize: 12 }}>
            <FileUp size={13} /> Load .txt File
            <input type="file" accept=".txt,.text" onChange={handleFileUpload} style={{ display: 'none' }} />
          </label>
        </div>

        <textarea
          className="textarea-cmd"
          placeholder="Paste a full message pack (for Initial Run) or a single live message (for Live Update)..."
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
        />

        {error && (
          <div style={{ marginTop: 8, color: '#fb7185', fontSize: 13 }}>
            Error: {error}
          </div>
        )}

        <div style={{ display: 'flex', gap: 10, marginTop: 10, flexWrap: 'wrap' }}>
          <button
            className="btn btn-primary"
            disabled={loading || !inputText.trim()}
            onClick={() => runMessages(true)}
          >
            <Send size={14} /> {loading ? 'Processing...' : 'Run Initial Pack (Reset)'}
          </button>
          <button
            className="btn btn-emerald"
            disabled={loading || !inputText.trim() || !hasData}
            onClick={() => runMessages(false)}
          >
            <Send size={14} /> {loading ? 'Updating...' : 'Send Live Update'}
          </button>
        </div>
      </section>

      {/* 6-Area Relief Plan Grid */}
      {hasData && plan && (
        <>
          <div className="grid-6" style={{ marginBottom: 20 }}>
            {/* 1. SHELTER */}
            <div className="cmd-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <span className="badge badge-cyan"><Building2 size={13} /> SHELTER</span>
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                  Cap: {fmtNum(plan.shelter.total_camp_capacity)} people
                </span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Resolved Families</span>
                <span className="stat-val">{fmtNum(plan.shelter.families_resolved)}</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Total People</span>
                <span className="stat-val">{fmtNum(plan.shelter.total_people)}</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Women & Children ({plan.shelter.women_children_pct}%)</span>
                <span className="stat-val">{fmtNum(plan.shelter.women_children_people)} (separate)</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Bedding Kits Cost</span>
                <span className="stat-val">Rs {fmtNum(plan.shelter.bedding_total_rs)}</span>
              </div>
              {Array.isArray(plan.shelter.camps) && plan.shelter.camps.length > 0 && (
                <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border)' }}>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 6 }}>CAMP ALLOCATION</div>
                  {plan.shelter.camps.map((c: any) => (
                    <div key={c.name} style={{ fontSize: 12, display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                      <span>{c.name}</span>
                      <span style={{ color: '#22d3ee', fontWeight: 600 }}>
                        {c.assigned_people}/{c.capacity_people} (W&C: {c.women_children_separate_section})
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 2. FOOD */}
            <div className="cmd-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <span className="badge badge-emerald"><Utensils size={13} /> FOOD</span>
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                  {plan.food.delivery_free ? 'Free Delivery' : 'Standard Delivery'}
                </span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Ration / Family / Day</span>
                <span className="stat-val">{fmtNum(plan.food.ration_kg_per_family_per_day)} kg</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Daily Total Ration</span>
                <span className="stat-val">{fmtNum(plan.food.daily_ration_kg)} kg</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">{plan.operation_days}-Day Total Ration</span>
                <span className="stat-val" style={{ color: '#34d399' }}>{fmtNum(plan.food.total_ration_kg)} kg</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Active Rate ({plan.food.active_price_source || '—'})</span>
                <span className="stat-val">Rs {fmtNum(plan.food.active_price_per_kg_rs)} / kg</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Total Food Cost</span>
                <span className="stat-val">Rs {fmtNum(plan.food.total_food_cost_rs)}</span>
              </div>
            </div>

            {/* 3. TRANSPORT */}
            <div className="cmd-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <span className="badge badge-amber"><Truck size={13} /> TRANSPORT</span>
                {Array.isArray(plan.transport.pickup_only_locations) && plan.transport.pickup_only_locations.length > 0 && (
                  <span style={{ fontSize: 11, color: '#fbbf24' }}>Road Restriction Active</span>
                )}
              </div>
              <div className="stat-row">
                <span className="stat-label">Truck Trips (Main Route)</span>
                <span className="stat-val">{fmtNum(plan.transport.truck_trips)} ({fmtNum(plan.transport.cargo_to_trucks_kg)} kg)</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">4x4 Pickup Trips (Restricted)</span>
                <span className="stat-val">{fmtNum(plan.transport.pickup_trips)} ({fmtNum(plan.transport.cargo_to_pickup_kg)} kg)</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Cold-Box + Gen Van Trips</span>
                <span className="stat-val">{fmtNum(plan.transport.cold_van_trips)}</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Total Transport Cost</span>
                <span className="stat-val">Rs {fmtNum(plan.transport.total_transport_cost_rs)}</span>
              </div>
              {Array.isArray(plan.transport.pickup_only_locations) && plan.transport.pickup_only_locations.length > 0 && (
                <div style={{ marginTop: 10, fontSize: 12, color: '#fbbf24', background: 'rgba(245,158,11,0.1)', padding: '6px 10px', borderRadius: 6 }}>
                  Pickup-only access: {plan.transport.pickup_only_locations.join(', ')}
                </div>
              )}
            </div>

            {/* 4. MEDICAL */}
            <div className="cmd-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <span className="badge badge-rose"><HeartPulse size={13} /> MEDICAL</span>
                <span style={{ fontSize: 12, color: plan.medical.cold_chain_requires_power ? '#34d399' : 'var(--text-muted)' }}>
                  {plan.medical.cold_chain_required ? 'Cold Chain Active' : 'Standard'}
                </span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Medicine Packs Needed</span>
                <span className="stat-val">{fmtNum(plan.medical.medicine_packs_needed)}</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Total Medical Cost</span>
                <span className="stat-val">Rs {fmtNum(plan.medical.total_medical_cost_rs)}</span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Doctor Coverage</span>
                <span className="stat-val">
                  {plan.medical.doctor_name || 'Doctor'} (until {plan.medical.doctor_until_hour ?? '—'}:00)
                </span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Cold-Chain Vehicle</span>
                <span className="stat-val" style={{ color: '#fb7185' }}>{plan.medical.assigned_cold_vehicle}</span>
              </div>
            </div>

            {/* 5. BUDGET */}
            <div className="cmd-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <span className="badge badge-violet"><Wallet size={13} /> BUDGET</span>
                <span style={{ fontSize: 11, color: '#a78bfa' }}>Pools Isolated</span>
              </div>
              {Array.isArray(plan.budget.pools) && plan.budget.pools.map((p: any) => {
                const pct = p.committed_rs > 0 ? Math.min(100, Math.round((p.planned_spend_rs / p.committed_rs) * 100)) : 0
                return (
                  <div key={p.pool_name} style={{ marginBottom: 10 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                      <span style={{ fontWeight: 600 }}>{p.pool_name}</span>
                      <span style={{ color: p.within_budget ? '#34d399' : '#fb7185' }}>
                        Rs {fmtNum(p.planned_spend_rs)} / {fmtNum(p.committed_rs)}
                      </span>
                    </div>
                    <div className="progress-track">
                      <div
                        className="progress-fill"
                        style={{
                          width: `${pct}%`,
                          background: p.within_budget ? '#8b5cf6' : '#f43f5e',
                        }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>

            {/* 6. VOLUNTEER SHIFTS */}
            <div className="cmd-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <span className="badge badge-sky"><Users size={13} /> VOLUNTEER SHIFTS</span>
                <span className={`badge ${plan.shifts.feasible ? 'badge-emerald' : 'badge-rose'}`}>
                  {plan.shifts.feasible ? 'FEASIBLE' : 'SHORTFALL'}
                </span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Confirmed / Required</span>
                <span className="stat-val">
                  {fmtNum(plan.shifts.volunteers_confirmed)} / {fmtNum(plan.shifts.volunteers_required_per_day)}
                </span>
              </div>
              <div className="stat-row">
                <span className="stat-label">Max Hours / Day</span>
                <span className="stat-val">{fmtNum(plan.shifts.max_hours_per_volunteer_day)} hrs</span>
              </div>
              {Array.isArray(plan.shifts.schedule) && (
                <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border)' }}>
                  {plan.shifts.schedule.map((s: any) => (
                    <div key={s.shift} style={{ fontSize: 12, marginBottom: 6 }}>
                      <div style={{ fontWeight: 600, color: '#38bdf8' }}>{s.shift}</div>
                      <div style={{ color: 'var(--text-secondary)' }}>
                        {s.total_volunteers} volunteers ({s.volunteers_per_camp}/camp) • {s.doctor_coverage}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Priority Rule & Unseen Custom Constraints */}
          <section className="cmd-card" style={{ marginBottom: 20 }}>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 4 }}>
              Shortage Priority Rule & Decision Provenance
            </div>
            <div style={{ fontSize: 13, color: '#e2e8f0', marginBottom: 10 }}>
              {plan.priority_rule}
            </div>
            {plan.custom_constraints.length > 0 && (
              <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px solid var(--border)' }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#fbbf24', marginBottom: 6 }}>
                  Additional Extracted Constraints ({plan.custom_constraints.length})
                </div>
                {plan.custom_constraints.map((cc, idx) => (
                  <div key={idx} style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginBottom: 3 }}>
                    • [{cc.area}] ({cc.source_message_id}): {cc.description}
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      {/* Flagged Messages (Rejected / Stale / Irrelevant) */}
      <section className="cmd-card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
          <AlertTriangle size={16} color="#fbbf24" />
          <strong style={{ fontSize: 14 }}>
            Flagged Messages — Rejected, Stale & Irrelevant ({state?.flagged_messages.length ?? 0})
          </strong>
        </div>

        {!state?.flagged_messages.length ? (
          <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>No flagged messages yet.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {state.flagged_messages.map((fm) => {
              const badgeCls =
                fm.status === 'rejected'
                  ? 'badge-rose'
                  : fm.status === 'stale'
                    ? 'badge-amber'
                    : 'badge-slate'
              return (
                <div
                  key={`${fm.message_id}-${fm.status}`}
                  style={{
                    background: 'var(--bg-base)',
                    border: '1px solid var(--border)',
                    borderRadius: 10,
                    padding: 12,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
                    <span className={`badge ${badgeCls}`}>{fm.status.toUpperCase()}</span>
                    <strong style={{ fontSize: 13 }}>{fm.message_id}</strong>
                    <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                      {fm.sender} {fm.date_str ? `• ${fm.date_str}` : ''}
                    </span>
                  </div>
                  <div style={{ fontSize: 13, color: '#f8fafc', marginBottom: 4 }}>
                    <strong>Reason:</strong> {fm.reason}
                  </div>
                  {fm.rule_violated && (
                    <div style={{ fontSize: 12.5, color: '#fda4af', marginBottom: 6 }}>
                      <strong>Rule:</strong> {fm.rule_violated}
                    </div>
                  )}
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', fontStyle: 'italic' }}>
                    “{fm.raw_text}”
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>

      {/* Collapsible Execution Trace Panel */}
      <section className="cmd-card">
        <div
          onClick={() => setTraceOpen(!traceOpen)}
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            cursor: 'pointer',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {traceOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
            <strong style={{ fontSize: 14 }}>
              Model Execution Trace ({state?.trace.length ?? 0} calls)
            </strong>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {state?.runs.map((r) => (
              <span key={r.run_id} className="badge badge-sky">
                {r.run_id} ({r.run_type}): {fmtNum(r.total_tokens)} tok • {r.duration_seconds.toFixed(2)}s
              </span>
            ))}
          </div>
        </div>

        {traceOpen && (
          <div style={{ marginTop: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            {!state?.trace.length ? (
              <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>No model calls recorded yet.</div>
            ) : (
              state.trace.map((tc: TraceCall) => {
                const isExp = !!expandedCalls[tc.call_number]
                return (
                  <div
                    key={tc.call_number}
                    style={{
                      background: 'var(--bg-base)',
                      border: '1px solid var(--border)',
                      borderRadius: 10,
                      padding: 12,
                    }}
                  >
                    <div
                      onClick={() => toggleCall(tc.call_number)}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        cursor: 'pointer',
                        flexWrap: 'wrap',
                        gap: 8,
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        {isExp ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        <strong style={{ fontSize: 13 }}>Call #{tc.call_number}</strong>
                        <span className="badge badge-violet">{tc.model_name}</span>
                        <span className="badge badge-cyan">{tc.area}</span>
                        <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                          {tc.run_id} ({tc.run_type})
                        </span>
                      </div>
                      <div style={{ fontSize: 12, color: '#38bdf8', fontVariantNumeric: 'tabular-nums' }}>
                        in: {fmtNum(tc.input_tokens)} • out: {fmtNum(tc.output_tokens)} •{' '}
                        <strong>total: {fmtNum(tc.total_tokens)}</strong>
                      </div>
                    </div>

                    {tc.error && (
                      <div style={{ marginTop: 6, fontSize: 12, color: '#fb7185' }}>
                        Error: {tc.error}
                      </div>
                    )}

                    {isExp && (
                      <div style={{ marginTop: 10, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                        <div>
                          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>INPUT</div>
                          <div className="mono-box">{tc.input_text}</div>
                        </div>
                        <div>
                          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>OUTPUT</div>
                          <div className="mono-box">{tc.output_text}</div>
                        </div>
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>
        )}
      </section>
    </div>
  )
}
