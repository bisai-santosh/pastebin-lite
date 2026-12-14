
import type {
  PasteCreateRequest,
  PasteCreateResponse,
  ApiErrorResponse,
} from '../types/paste'

export async function createPaste(
  payload: PasteCreateRequest,
): Promise<PasteCreateResponse> {
  let response: Response

  try {
    response = await fetch('/api/pastes', {
      method: 'POST',

      headers: {
        'Content-Type': 'application/json',
      },

      body: JSON.stringify(payload),
    })
  } catch {
    throw new Error(
      'Unable to connect to the server. Please try again.',
    )
  }

  if (!response.ok) {
    let errorMessage = `Request failed (${response.status})`

    try {
      const data: ApiErrorResponse = await response.json()

      if (Array.isArray(data.details) && data.details.length > 0) {
        errorMessage = data.details
          .map((detail) => {
            const field = detail.field.replace(/^body\./, '')
            return `${field}: ${detail.message}`
          })
          .join('\n')
      } else if (typeof data.error === 'string') {
        errorMessage = data.error
      }
    } catch {
      // Keep the fallback message for non-JSON responses.
    }

    throw new Error(errorMessage)
  }

  const data: PasteCreateResponse = await response.json()

  if (
    typeof data.id !== 'string' ||
    !data.id ||
    typeof data.url !== 'string'
  ) {
    throw new Error('Invalid response received from the server.')
  }

  let shareUrl: URL

  try {
    shareUrl = new URL(data.url)
  } catch {
    throw new Error('The server returned an invalid sharing URL.')
  }

  if (
    !['http:', 'https:'].includes(shareUrl.protocol) ||
    shareUrl.pathname !== `/p/${data.id}`
  ) {
    throw new Error('The server returned an invalid sharing URL.')
  }

  return data
}
