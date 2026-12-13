import fs from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(__dirname, '../../..')

export const defaultBaseUrl = process.env.LOCAL_BASE_URL?.trim() || 'http://localhost:3000'
export const appBaseUrl = process.env.APP_BASE_URL?.trim() || defaultBaseUrl
export const graphqlEndpointUrl =
  process.env.GRAPHQL_URL?.trim() || `${defaultBaseUrl}/graphql`
export const hostedBaseUrl = process.env.HOSTED_BASE_URL?.trim() || ''
export const hostedLoginUrl =
  process.env.HOSTED_LOGIN_URL?.trim() || (hostedBaseUrl ? `${hostedBaseUrl}/login` : '')
export const hostedRemoteGraphqlBaseUrl =
  process.env.HOSTED_REMOTE_GRAPHQL_BASE_URL?.trim() ||
  process.env.GRAPHQL_FALLBACK_URL?.trim() ||
  ''

export function readRequiredEnv(name) {
  const value = process.env[name]?.trim()

  if (!value) {
    throw new Error(`Missing required environment variable: ${name}`)
  }

  return value
}

export function readOptionalNumber(name, fallback) {
  const value = process.env[name]?.trim()

  if (!value) return fallback

  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : fallback
}

export async function ensureDirForFile(filePath) {
  await fs.mkdir(path.dirname(filePath), { recursive: true })
}

export async function writeJson(filePath, data) {
  await ensureDirForFile(filePath)
  await fs.writeFile(filePath, `${JSON.stringify(data, null, 2)}\n`, 'utf8')
}

export function resolveArtifactPath(envName, fallbackRelativePath) {
  const envValue = process.env[envName]?.trim()
  if (envValue) return path.resolve(repoRoot, envValue)
  return path.resolve(repoRoot, fallbackRelativePath)
}

export function pickHeaders(headers, keys) {
  const normalized = Object.fromEntries(Object.entries(headers ?? {}).map(([key, value]) => [key.toLowerCase(), String(value)]))
  return Object.fromEntries(keys.filter(key => normalized[key]).map(key => [key, normalized[key]]))
}

export function createAssertion(name, passed, details) {
  return { name, passed, details }
}

export function looksLikeHtmlDocument(text) {
  return /<html[\s>]|<!doctype html/i.test(text)
}

export function detectNoSuchKey(text, headers = {}) {
  const normalizedHeaders = Object.fromEntries(
    Object.entries(headers ?? {}).map(([key, value]) => [key.toLowerCase(), String(value)]),
  )
  return normalizedHeaders['x-amz-error-code'] === 'NoSuchKey' || /NoSuchKey/i.test(text)
}
