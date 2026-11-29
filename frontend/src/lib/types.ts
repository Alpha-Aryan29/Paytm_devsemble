export interface Shop {
  id: number
  name: string
  slug: string
  owner_name: string
  phone: string
  locality: string
  address: string
  category: string
  eta_mins: number
  paytm_upi_id: string
  mitra_merchant_id?: number | null
  mitra_campaign_slug?: string | null
  is_open: boolean
  approval_status: 'APPROVED' | 'PENDING' | 'SUSPENDED'
  is_featured: boolean
  rating_tenths: number
  badge_text?: string | null
  image_url?: string | null
  product_count: number
  order_count: number
  revenue_paise: number
  created_at?: string | null
}

export interface Product {
  id: number
  shop_id: number
  shop_name?: string
  shop_locality?: string
  shop_eta_mins?: number
  shop_is_open?: boolean
  name: string
  category: string
  unit_label: string
  price_paise: number
  mrp_paise: number
  stock_qty: number
  is_available: boolean
  emoji: string
  image_url?: string | null
  description?: string | null
}

export interface OrderItemLine {
  product_id: number
  name: string
  unit_label: string
  qty: number
  unit_price_paise: number
  line_total_paise: number
  emoji?: string
  image_url?: string | null
}

export interface Order {
  id: number
  order_code: string
  shop_id: number
  shop_name: string
  shop_eta_mins: number
  customer_name: string
  customer_phone: string
  locality: string
  delivery_address: string
  items_json: OrderItemLine[]
  subtotal_paise: number
  delivery_fee_paise: number
  total_paise: number
  payment_status: string
  order_status: string
  upi_uri?: string | null
  payment_mode: string
  created_at?: string | null
  paid_at?: string | null
}

export interface MitraDrop {
  title: string
  slug: string
  item_name: string
  description?: string | null
  marketing_copy?: string | null
  target_price_paise: number
  base_price_paise: number
  voucher_deposit_paise: number
  total_spots: number
  spots_left: number
  state: string
  ends_at?: string | null
  is_active: boolean
  merchant_name?: string | null
  image_url?: string | null
  local_shop_id?: number | null
  local_shop_name?: string | null
  local_locality?: string | null
  mitra_merchant_id?: number | null
  guarantee?: {
    target_units: number
    paid_units: number
    deadline?: string | null
    token_paise: number
    refunded: boolean
  } | null
}

export interface DemandRequest {
  id: number
  query_text: string
  locality: string
  customer_name: string
  synced_to_mitra: boolean
  mitra_merchant_id?: number | null
  sync_note?: string | null
  created_at?: string | null
}

export interface MitraStatus {
  mitra_online: boolean
  mitra_base_url: string
  env: string
  app?: string
  error?: string
}

export interface AdminOverview {
  shops: {
    total: number
    approved: number
    pending: number
    suspended: number
    open_now: number
    mitra_linked: number
  }
  products: {
    total: number
    available: number
    out_of_stock: number
  }
  orders: {
    total: number
    paid: number
    delivered: number
    gmv_paise: number
  }
  demand: {
    total: number
    synced_to_mitra: number
  }
  mitra: MitraStatus
}
