/**
 * Cliente HTTP del backend de Musicia.
 *
 * La URL base viene del entorno (VITE_API_BASE_URL) con un valor por defecto
 * para desarrollo local. Ningún componente debe escribir la URL a mano.
 */
import axios from 'axios'
import { releaseAudioSources } from './audio_player'
import { actionError, isEnginePollBlip, isTransportBlip, staleTransportError } from './transport_error'

export { actionError, isEnginePollBlip, isTransportBlip, staleTransportError }

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'

/** Cadencia de consulta del estado de una generación (ms). */
export const JOB_POLL_INTERVAL_MS = 3000

/** Cortes seguidos del sondeo antes de dar el trabajo local por perdido. */
export const JOB_POLL_MAX_MISSES = 5

/** Espera compartida de las consultas de borrador y vista previa. */
export const PROMPT_PREVIEW_DEBOUNCE_MS = 300

/**
 * Tope del chequeo de la pastilla. Tiene que ser mayor que
 * `acestep.health_timeout` (3 s): así un motor apagado contesta
 * "no está" y un silencio de la API no se confunde con eso.
 */
export const HEALTH_PROBE_MS = 8000

/** Cadencia para quitar un corte de red cuando /health ya contestó. */
export const TRANSPORT_ERROR_CLEAR_MS = 1000

/** style_translation.load_timeout_seconds. La primera carga del traductor. */
export const TRANSLATION_LOAD_TIMEOUT_MS = 180000
/** style_translation.request_timeout_seconds. Una frase con el modelo ya cargado. */
export const TRANSLATION_REQUEST_TIMEOUT_MS = 120000
/** La vista previa espera la carga y la frase. No crea un trabajo. */
export const PREVIEW_TIMEOUT_MS = TRANSLATION_LOAD_TIMEOUT_MS + TRANSLATION_REQUEST_TIMEOUT_MS
/**
 * Cubre hasta 300 s de arranque del motor, 300 s de petición al LM y margen
 * para health y transporte. El servidor mantiene la lease durante todo ello.
 */
export const LYRICS_TIMEOUT_MS = 660000
/**
 * El envío espera la traducción y después el arranque del motor y su petición
 * de aceptación. El plazo de letras cubre arranque, petición y margen; el
 * cliente no debe cortar antes porque el servidor puede seguir y encolar.
 */
export const GENERATE_SUBMIT_TIMEOUT_MS = PREVIEW_TIMEOUT_MS + LYRICS_TIMEOUT_MS
const previewClient = axios.create({ baseURL: API_BASE_URL, timeout: PREVIEW_TIMEOUT_MS })

const client = axios.create({ baseURL: API_BASE_URL, timeout: 30000 })

const lyricsClient = axios.create({ baseURL: API_BASE_URL, timeout: LYRICS_TIMEOUT_MS })

/** Las operaciones de estudio (análisis rítmico, separación) tardan minutos. */
export const STUDIO_TIMEOUT_MS = 900000
const slowClient = axios.create({ baseURL: API_BASE_URL, timeout: STUDIO_TIMEOUT_MS })

const describeError = (error) => {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  // FastAPI devuelve los errores de validación (422) como lista: se enseñan
  // legibles en vez del genérico «Request failed with status code 422».
  if (Array.isArray(detail)) {
    const msgs = detail.map((d) => String(d?.msg ?? '').replace(/^Value error,\s*/i, '')).filter(Boolean)
    if (msgs.length > 0) return msgs.join(' · ')
  }
  const message = error?.message ?? ''
  if (!error?.response && /timeout/i.test(message)) return 'La API tardó demasiado en contestar.'
  if (!error?.response && /Network Error|ECONNREFUSED|ECONNABORTED/i.test(message)) return 'La API no contesta.'
  return message || 'Error desconocido'
}

export const api = {
  engineHealth: async () => {
    try {
      const { data } = await client.get('/health', { timeout: HEALTH_PROBE_MS })
      return data
    } catch (error) {
      // Sin respuesta HTTP la API no ha dicho que el motor esté apagado.
      const noAnswer = !error?.response
      return {
        api: 'error',
        engine: { reachable: false, unknown: noAnswer, error: describeError(error) },
      }
    }
  },

  musicConfig: async () => {
    const { data } = await client.get('/music/config')
    return data
  },

  generationPreview: async (payload) => {
    try {
      const { data } = await previewClient.post('/music/preview', payload)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  styleEnglish: async (prompt) => {
    try {
      const { data } = await previewClient.post('/music/style-english', { prompt })
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  remixPreview: async (payload) => {
    try {
      const { data } = await previewClient.post('/music/remix/preview', payload)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  remixAiPreview: async (payload) => {
    try {
      const { data } = await slowClient.post('/audio/remix/ai/preview', payload)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  remixCapabilities: async () => {
    try {
      const { data } = await client.get('/music/remix/capabilities')
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  remixAnalyze: async (payload) => {
    try {
      const { data } = await client.post('/music/remix/analyze', payload)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  remixAnalyzeStatus: async (jobId) => {
    try {
      const { data } = await client.get(`/music/remix/analyze/${encodeURIComponent(jobId)}`)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  remixProject: async (payload) => {
    try {
      const { data } = await client.post('/music/remix/project', payload, { timeout: GENERATE_SUBMIT_TIMEOUT_MS })
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  remixSeparate: async (payload) => {
    try {
      const { data } = await client.post('/music/remix/separate', payload)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  /** Pide parar la secuencia: se entrega lo hecho hasta el paso actual. */
  remixProjectStop: async (jobId) => {
    try {
      const { data } = await client.post(`/music/remix/project/${encodeURIComponent(jobId)}/stop`)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  separateJob: async (jobId) => {
    try {
      const { data } = await client.get(`/audio/separate/${encodeURIComponent(jobId)}`)
      return data
    } catch (error) { throw new Error(describeError(error)) }
  },

  /** Capas detectadas del prompt + chips sugeridos (catálogo del backend). */
  styleOptions: async (prompt) => {
    try {
      const { data } = await client.get('/music/style_options', {
        params: { prompt },
        timeout: HEALTH_PROBE_MS,
      })
      return data
    } catch {
      return null
    }
  },

  /** Glosario real de estilos: catálogo de Musicia + vocabulario del motor.
   *  Un corte de red devuelve null para reintentar. Un fallo escrito se propaga. */
  genreGlossary: async (q, limit = 50) => {
    try {
      const { data } = await client.get('/music/genre_glossary', { params: { q, limit } })
      return data
    } catch (error) {
      const message = actionError(describeError(error))
      if (message == null) return null
      throw new Error(message)
    }
  },

  /** Combinaciones de dos estilos que existen en el vocabulario del modelo.
   *  Un corte de red devuelve null para reintentar. Un fallo escrito se propaga. */
  genreCombine: async (a, b, limit = 50) => {
    try {
      const { data } = await client.get('/music/genre_glossary/combine', { params: { a, b, limit } })
      return data
    } catch (error) {
      const message = actionError(describeError(error))
      if (message == null) return null
      throw new Error(message)
    }
  },

  /** Modelo residente. No cambia el que está en la GPU. */
  musicModels: async () => {
    try {
      const { data } = await client.get('/music/models', { timeout: HEALTH_PROBE_MS })
      return data
    } catch {
      return null
    }
  },

  generateMusic: async (payload) => {
    try {
      const { data } = await client.post('/music/generate', payload, { timeout: GENERATE_SUBMIT_TIMEOUT_MS })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Letra automática con el LM local del motor (borrador editable). */
  writeLyrics: async (payload) => {
    try {
      const { data } = await lyricsClient.post('/music/write_lyrics', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Propuesta de cuadre de tempo/fase de una pareja de pistas (sin mezclar). */
  mixPlan: async (payload) => {
    try {
      const { data } = await slowClient.post('/audio/mix/plan', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** ¿Está instalado el motor de separación de voces? */
  separateStatus: async () => {
    try {
      const { data } = await slowClient.get('/audio/separate/status')
      return data
    } catch (error) {
      return { available: false, device: 'cpu', message: describeError(error) }
    }
  },

  /** Extrae voces y base. La API responde al momento y este cliente espera el job. */
  separate: async (payload, onUpdate) => {
    try {
      const { data: started } = await client.post('/audio/separate', payload)
      const jobId = started.job_id
      let misses = 0
      for (;;) {
        try {
          const { data: job } = await client.get(`/audio/separate/${jobId}`)
          misses = 0
          if (typeof onUpdate === 'function') onUpdate(job)
          if (job.status === 'succeeded') return job
          if (job.status === 'failed') {
            const failed = new Error(job.error ?? 'La separación falló')
            failed.hard = true
            throw failed
          }
        } catch (error) {
          if (error.hard) throw error
          const message = describeError(error)
          const gone = /no existe|no encontrada/i.test(message)
          misses += 1
          if (gone || misses >= JOB_POLL_MAX_MISSES) throw new Error(message)
        }
        await new Promise((r) => setTimeout(r, JOB_POLL_INTERVAL_MS))
      }
    } catch (error) {
      if (error.hard) throw error
      throw new Error(describeError(error))
    }
  },

  /** Tempo y fase del golpe de una pista. sourceKind desambigua homónimos bib/sub. */
  groove: async (name, sourceKind = null) => {
    try {
      const qs = sourceKind ? `?source_kind=${encodeURIComponent(sourceKind)}` : ''
      const { data } = await slowClient.get(`/audio/groove/${encodeURIComponent(name)}${qs}`)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Fuerza el tempo: 'half' | 'double' | 'bpm' (medio/doble tiempo para bootlegs). */
  setTempo: async (payload) => {
    try {
      const { data } = await slowClient.post('/audio/tempo', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Exporta un loop de la pista. */
  makeLoop: async (payload) => {
    try {
      const { data } = await slowClient.post('/audio/loop', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Funde varias pistas. El tempo solo se iguala si el ajuste es pequeño. */
  crossfade: async (payload) => {
    try {
      const { data } = await slowClient.post('/audio/crossfade', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Remix con IA: base nueva desde prompt + voz original (con job). */
  remixAi: async (payload) => {
    try {
      const { data } = await slowClient.post('/audio/remix/ai', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  remixAiStatus: async (jobId) => {
    try {
      const { data } = await slowClient.get(`/audio/remix/ai/${jobId}`)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  musicStatus: async (jobId) => {
    try {
      const { data } = await client.get(`/music/status/${jobId}`)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  exportDawStatus: async () => {
    try {
      const { data } = await slowClient.get('/audio/export-daw/status')
      return data
    } catch (err) {
      throw new Error(actionError(err.response?.data?.detail || err.message))
    }
  },

  exportDawJob: async (jobId) => {
    try {
      const { data } = await client.get(`/audio/export-daw/${encodeURIComponent(jobId)}`)
      return data
    } catch (err) {
      throw new Error(actionError(err.response?.data?.detail || err.message))
    }
  },

  exportDaw: async (payload, onUpdate) => {
    try {
      const { data: started } = await client.post('/audio/export-daw', payload)
      const jobId = started.job_id
      onUpdate?.({ phase: 'En cola…' })
      for (;;) {
        try {
          const { data: job } = await client.get(`/audio/export-daw/${jobId}`)
          onUpdate?.(job)
          if (job.status === 'succeeded') return job
          if (job.status === 'failed') throw new Error(job.error || 'La exportación DAW no terminó bien')
        } catch (err) {
          if (err?.response?.status === 404) throw err
        }
        await new Promise((r) => setTimeout(r, JOB_POLL_INTERVAL_MS))
      }
    } catch (err) {
      throw new Error(actionError(err.response?.data?.detail || err.message))
    }
  },

  audioUrl: (name) => `${API_BASE_URL}/music/audio/${encodeURIComponent(name)}`,

  /** Biblioteca: MP3 reales en backend/outputs/ */
  library: async () => {
    try {
      const { data } = await client.get('/music/library')
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  deleteAudio: async (name) => {
    try {
      releaseAudioSources([api.audioUrl(name)])
      const { data } = await client.delete(`/music/audio/${encodeURIComponent(name)}`)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Borrado en bloque de la biblioteca (una petición, reporte por archivo). */
  deleteMany: async (names) => {
    try {
      releaseAudioSources(names.map((name) => api.audioUrl(name)))
      const { data } = await client.post('/music/audio/delete_many', { names })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Renombra una pista (biblioteca o subida). Si el nombre existe, la app numera. */
  renameAudio: async (name, newName, sourceKind = null) => {
    try {
      const { data } = await client.patch(`/music/audio/${encodeURIComponent(name)}`, { new_name: newName, source_kind: sourceKind })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Post-proceso real: gain (dB), fades (ms) y recorte (s). */
  processAudio: async (payload) => {
    try {
      const { data } = await client.post('/audio/process', payload, { timeout: 120000 })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Sube un MP3/WAV y devuelve el análisis DSP + hipótesis (música/voz/mixta). */
  uploadAudio: async (file, onProgress) => {
    const form = new FormData()
    form.append('file', file)
    try {
      const { data } = await client.post('/audio/upload', form, {
        timeout: 120000,
        onUploadProgress: onProgress,
      })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Lista los audios subidos. */
  uploads: async () => {
    try {
      const { data } = await client.get('/audio/uploads')
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  uploadUrl: (name) => `${API_BASE_URL}/audio/uploads/file/${encodeURIComponent(name)}`,

  deleteUpload: async (name) => {
    try {
      const { data } = await client.delete(`/audio/uploads/${encodeURIComponent(name)}`)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Remix DSP real: tempo, pitch, reverse, gain, fades, recorte. */
  remix: async (payload) => {
    try {
      const { data } = await client.post('/audio/remix', payload, { timeout: 300000 })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Prepara principal, matices y detalles sin mutar el texto editable del usuario. */
  enhancePrompt: async (payload) => {
    try {
      const { data } = await previewClient.post('/music/enhance_prompt', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Prompt sugerido para remixar/re-crear un audio subido (desde su análisis). */
  remixPrompt: async (payload) => {
    try {
      const { data } = await client.post('/audio/remix_prompt', payload)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Cola de trabajos de la sesión (activos primero). */
  processLogs: async () => {
    try {
      const { data } = await client.get('/music/process-logs', { timeout: HEALTH_PROBE_MS })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  musicJobs: async () => {
    try {
      const { data } = await client.get('/music/jobs')
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Busca un trabajo por id en la cola (útil tras un reinicio de la API). */
  findJob: async (jobId) => {
    try {
      const { data } = await client.get('/music/jobs', { timeout: HEALTH_PROBE_MS })
      const items = data?.items ?? []
      return items.find((item) => item.job_id === jobId) ?? null
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Para un trabajo en curso (el motor se reinicia si estaba trabajando). */
  cancelJob: async (jobId) => {
    try {
      const { data } = await client.post(`/music/jobs/${encodeURIComponent(jobId)}/cancel`)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Picos de amplitud para la forma de onda (buckets entre 50 y 2000). sourceKind desambigua homónimos bib/sub. */
  audioPeaks: async (name, buckets = 400, sourceKind = null) => {
    try {
      const qs = sourceKind ? `&source_kind=${encodeURIComponent(sourceKind)}` : ''
      const { data } = await client.get(`/audio/peaks/${encodeURIComponent(name)}?buckets=${buckets}${qs}`)
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },

  /** Mezcla real de 2 pistas con ganancias en dB (/audio/mix ya existía). */
  mixTracks: async (payload) => {
    try {
      const { data } = await client.post('/audio/mix', payload, { timeout: 120000 })
      return data
    } catch (error) {
      throw new Error(describeError(error))
    }
  },
}
