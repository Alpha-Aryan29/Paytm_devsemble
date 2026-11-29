export interface Merchant {
  id: number
  name: string
  email: string
  capabilities: string[]
  capacity_per_day: number
  budget_paise: number
}

export interface Campaign {
  id: number
  merchant_id: number
  title: string
  slug: string
  item_name: string
  version: number
  state: string
  base_price_paise: number
  target_price_paise: number
  cost_price_paise: number
  fixed_cost_paise: number
  voucher_deposit_paise: number
  min_units: number
  max_units: number
  reserved_units: number
  production_days: number
  costs_verified: boolean
  approved_version?: number | null
  marketing_copy?: string
  terms?: string
  ends_at?: string | null
}

export interface GateResult {
  passed: boolean
  reason: string
  details: Record<string, any>
  fix?: string | null
}

export interface ReadinessData {
  campaign_id: number
  state: string
  version: number
  is_ready: boolean
  readiness_score: number
  break_even_units: number
  buffered_target_units: number
  confirmed_units: number
  capacity_units: number
  required_cash_paise: number
  merchant_budget_paise: number
  unit_contribution_paise: number
  projected_margin_paise: number
  pending_units?: number
  gates: Record<string, GateResult>
  credit_paise?: number
  loan_offer?: LoanOffer | null
}

/** Demo working-capital offer (backend engine/working_capital.py). Never a real credit decision. */
export interface LoanOffer {
  campaign_id: number
  eligible: boolean
  amount_paise: number
  shortfall_paise: number
  pipeline_paise: number
  limit_paise: number
  credit_paise: number
  reason: string
  disclaimer: string
}

export interface Reservation {
  id: number
  customer_name: string
  customer_phone: string
  customer_email?: string
  units_reserved: number
  deposit_paid_paise: number
  idempotency_key: string
  voucher_code: string
  status: string
  sizes?: Record<string, number> | null
  line_items?: { name: string; size: string }[] | null
  paid_at?: string | null
  consent_at?: string
  created_at?: string
}

export type CampaignPatch = Partial<
  Pick<Campaign, 'target_price_paise' | 'cost_price_paise' | 'fixed_cost_paise' | 'production_days' | 'max_units' | 'costs_verified'>
>
