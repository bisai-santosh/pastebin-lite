
export interface PasteCreateRequest {
  content: string
  ttl_seconds?: number
  max_views?: number
}

export interface PasteCreateResponse {
  id: string
  url: string
}

export interface ValidationError {
  field: string
  message: string
}

export interface ApiErrorResponse {
  error?: string
  details?: ValidationError[]
}
