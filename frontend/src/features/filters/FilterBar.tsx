import { CalendarDays, Filter, RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { FilterValues, Options } from './model'
import { title } from '../../utils/format'

export type Choice = { value: string; label: string }
export type CustomField = { key: string; label: string; options?: Choice[]; min?: number; max?: number }

export function SelectFilter({ label, value, options, onChange, all }: {
  label: string; value: string; options: Choice[]; onChange: (value: string) => void; all?: string
}) {
  return <label className="filter-field"><span>{label}</span><select value={value} onChange={(e) => onChange(e.target.value)}>
    {all && <option value="">{all}</option>}
    {options.map((option) => <option value={option.value} key={option.value}>{option.label}</option>)}
  </select></label>
}

export function DateRangePicker({ values, fields, change }: {
  values: FilterValues; fields: readonly string[]; change: (key: string, value: string) => void
}) {
  return <>{([['start_date', 'Start date'], ['end_date', 'End date'], ['as_of_date', 'As-of date']] as const)
    .filter(([key]) => fields.includes(key)).map(([key, label]) =>
      <label key={key} className="filter-field"><span>{label}</span>
        <span className="date-field">
          <input type="text" placeholder="YYYY-MM-DD" title="Use YYYY-MM-DD" pattern="[0-9]{4}-[0-9]{2}-[0-9]{2}"
            value={values[key] ?? ''} required={key !== 'as_of_date'}
            onChange={(event) => change(key, event.target.value)}/>
          <CalendarDays size={13} aria-hidden="true"/>
        </span>
      </label>)}</>
}

const displayCountry = new Intl.DisplayNames(['en'], { type: 'region' })

export function FilterBar({ values, options, fields, custom = [] }: {
  values: FilterValues; options: Options; fields: readonly string[]; custom?: CustomField[]
}) {
  const [search, setSearch] = useSearchParams()
  return <FilterDraft key={search.toString() + values.start_date + values.end_date} values={values} options={options}
    fields={fields} custom={custom} apply={(draft) => {
      const next = new URLSearchParams(search)
      for (const key of fields) {
        if (draft[key]) next.set(key, draft[key])
        else next.delete(key)
      }
      next.delete('offset')
      setSearch(next)
    }} reset={() => setSearch({})}/>
}

function FilterDraft({ values, options, fields, custom, apply, reset }: {
  values: FilterValues; options: Options; fields: readonly string[]; custom: CustomField[]
  apply: (draft: FilterValues) => void; reset: () => void
}) {
  const [draft, setDraft] = useState(values)
  const [error, setError] = useState('')
  function change(key: string, value: string) {
    setDraft((previous) => ({ ...previous, [key]: value }))
    setError('')
  }
  const select = (key: string, label: string, choices: Choice[], all?: string) => fields.includes(key) &&
    <SelectFilter label={label} value={draft[key] ?? ''} options={choices} onChange={(v) => change(key, v)} all={all}/>
  return <form className="filter-bar" aria-label="Report filters" onSubmit={(event) => {
    event.preventDefault()
    for (const key of ['start_date', 'end_date', 'as_of_date'].filter((key) => fields.includes(key))) {
      if (!draft[key]) continue
      const date = new Date(draft[key] + 'T00:00:00Z')
      if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== draft[key]) {
        setError('Enter a valid calendar date in YYYY-MM-DD format.')
        return
      }
    }
    if (fields.includes('start_date') && draft.start_date > draft.end_date) {
      setError('Start date must be on or before end date.')
      return
    }
    apply(draft)
  }}>
    <div className="filter-heading"><span><Filter size={15}/> Report filters</span>
      <button type="button" className="text-button" onClick={() => { setDraft(values); setError(''); reset() }}><RotateCcw size={13}/> Reset filters</button>
    </div>
    <div className="filter-controls">
      <DateRangePicker values={draft} fields={fields} change={change}/>
      {select('country', 'Country', options.countries.map((value) => ({ value, label: displayCountry.of(value) ?? value })), 'All countries')}
      {select('acquisition_channel', 'Acquisition channel', options.acquisition_channels.map(({ code, name }) => ({ value: code, label: name })), 'All channels')}
      {select('currency', 'Currency', (options.currencies.length ? options.currencies : ['USD']).map((value) => ({ value, label: value })))}
      {select('grain', 'Group by', options.grains.map((value) => ({ value, label: title(value) })))}
      {custom.length > 0 && <fieldset className="local-filters"><legend>Dashboard options</legend>
      {custom.map((item) => item.options ?
        <SelectFilter key={item.key} label={item.label} value={draft[item.key] ?? item.options[0]?.value}
          options={item.options} onChange={(v) => change(item.key, v)}/> :
        <label key={item.key} className="filter-field"><span>{item.label}</span>
          <input type="number" min={item.min} max={item.max} value={draft[item.key] ?? ''}
            onChange={(event) => change(item.key, event.target.value)}/></label>)}
      </fieldset>}
      <button className="button primary" type="submit">Apply filters</button>
    </div>
    {error && <p className="filter-error" role="alert">{error}</p>}
  </form>
}
