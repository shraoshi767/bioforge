import type { FormField, Value } from '../types'

export interface Answer {
  value?: Value
  text?: string // raw text of a number field
  unit?: string
  unknown?: boolean
}

export default function Field({ field, answer, error, onChange }: {
  field: FormField
  answer: Answer
  error?: string
  onChange: (next: Answer) => void
}) {
  const id = `f-${field.name}`
  const helpId = `${id}-help`
  const describedBy = [field.help ? helpId : '', error ? `${id}-error` : ''].join(' ').trim()
  const needed = field.required_for.length > 0
  const heading = (
    <>
      {field.label}
      {field.unit && field.type === 'number' && !field.units && ` (${field.unit})`}
      {needed && <span className="needed"> · needed for estimates</span>}
    </>
  )
  const help = field.help && <p className="help" id={helpId}>{field.help}</p>
  const problem = error && <p className="error" id={`${id}-error`} role="alert">{error}</p>

  if (field.type === 'number') {
    return (
      <div className="field">
        <label htmlFor={id}>{heading}</label>
        {help}
        <div className="row">
          <input id={id} type="number" inputMode="decimal" step={field.integer ? 1 : 'any'}
            value={answer.text ?? ''} disabled={answer.unknown} aria-describedby={describedBy}
            aria-invalid={!!error}
            onChange={(e) => onChange({ ...answer, text: e.target.value })} />
          {field.units && (
            <select aria-label={`Unit for ${field.label}`} value={answer.unit ?? field.units[0]}
              onChange={(e) => onChange({ ...answer, unit: e.target.value })}>
              {field.units.map((u) => <option key={u} value={u}>{u}</option>)}
            </select>
          )}
          {field.unknown_allowed && field.required_for.length === 0 && (
            <label className="check">
              <input type="checkbox" checked={!!answer.unknown}
                onChange={(e) => onChange({ unit: answer.unit, unknown: e.target.checked })} />
              I don&apos;t know
            </label>
          )}
        </div>
        {problem}
      </div>
    )
  }

  if (field.type === 'multiselect') {
    const chosen = (answer.value as string[] | undefined) ?? null
    const toggle = (value: string, on: boolean) => {
      const next = new Set(chosen ?? [])
      if (on) next.add(value)
      else next.delete(value)
      onChange({ value: next.size ? [...next] : undefined })
    }
    return (
      <fieldset className="field" aria-describedby={describedBy}>
        <legend>{heading}</legend>
        {help}
        {field.options!.map((option) => (
          <label className="check" key={option.value}>
            <input type="checkbox" checked={!!chosen?.includes(String(option.value))}
              onChange={(e) => toggle(String(option.value), e.target.checked)} />
            {option.label}
          </label>
        ))}
        <label className="check">
          <input type="checkbox" checked={chosen !== null && chosen.length === 0}
            onChange={(e) => onChange({ value: e.target.checked ? [] : undefined })} />
          None of these
        </label>
        {field.required_for.length === 0 && <label className="check">
          <input type="checkbox" checked={!!answer.unknown}
            onChange={(e) => onChange({ unknown: e.target.checked })} />
          I don&apos;t know
        </label>}
        {problem}
      </fieldset>
    )
  }

  const options: { value: Value; label: string }[] =
    field.type === 'boolean'
      ? [{ value: true, label: 'Yes' }, { value: false, label: 'No' }]
      : field.options!
  return (
    <fieldset className="field" aria-describedby={describedBy}>
      <legend>{heading}</legend>
      {help}
      <div className="options">
        {options.map((option) => (
          <label className="check" key={String(option.value)}>
            <input type="radio" name={id} checked={!answer.unknown && answer.value === option.value}
              onChange={() => onChange({ value: option.value })} />
            {option.label}
          </label>
        ))}
        {field.unknown_allowed && field.required_for.length === 0 && (
          <label className="check">
            <input type="radio" name={id} checked={!!answer.unknown}
              onChange={() => onChange({ unknown: true })} />
            I don&apos;t know
          </label>
        )}
      </div>
      {problem}
    </fieldset>
  )
}
