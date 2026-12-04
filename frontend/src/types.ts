export interface ModelOption {
  id: string
  provider: string
  label: string
  justification: string
}

export interface TraceCall {
  call_number: number
  run_id: string
  run_type: 'initial' | 'update'
  model_name: string
  area: string
  input_text: string
  output_text: string
  input_tokens: number
  output_tokens: number
  total_tokens: number
  error?: string | null
}

export interface FlaggedMessage {
  message_id: string
  sender: string
  date_str: string
  raw_text: string
  status: 'rejected' | 'stale' | 'irrelevant'
  reason: string
  rule_violated: string
  run_id: string
}

export interface DecisionTraceItem {
  area: string
  decision: string
  source_message_ids: string[]
  rule: string
}

export interface RunSummary {
  run_id: string
  run_type: 'initial' | 'update'
  message_count: number
  model_calls: number
  input_tokens: number
  output_tokens: number
  total_tokens: number
  duration_seconds: number
  areas_called: string[]
}

export interface SystemState {
  messages: Array<{ id: string; sender: string; date_str: string; raw_text: string }>
  accepted_fact_ids: string[]
  flagged_messages: FlaggedMessage[]
  plan: {
    operation_days: number
    date_range: string
    shelter: Record<string, any>
    food: Record<string, any>
    transport: Record<string, any>
    medical: Record<string, any>
    budget: Record<string, any>
    shifts: Record<string, any>
    priority_rule: string
    custom_constraints: Array<Record<string, any>>
    decisions: DecisionTraceItem[]
  }
  trace: TraceCall[]
  runs: RunSummary[]
  total_tokens_all_runs: number
}
