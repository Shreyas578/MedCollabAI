import React, { useEffect, useState } from 'react'
import { CalendarDays } from 'lucide-react'

function PatientQuestion({ visit, token }) {
  const [draft, setDraft] = useState(visit.question || '')
  const [message, setMessage] = useState('')
  const [saving, setSaving] = useState(false)
  async function save(e) {
    e.preventDefault()
    setSaving(true)
    try {
      const res = await fetch('/api/visits/' + visit.id + '/question', {
        method: 'PUT',
        headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: draft.trim() }),
      })
      if (!res.ok) throw new Error()
      setMessage('Question shared with your specialist.')
    } catch { setMessage('Could not save your question. Please try again.') }
    finally { setSaving(false) }
  }
  return <form onSubmit={save} className="form-group">
    <label htmlFor={'question-' + visit.id}>Your question for this visit</label>
    <textarea id={'question-' + visit.id} maxLength={500} rows={2} value={draft} onChange={e => { setDraft(e.target.value); setMessage('') }} />
    <button className="quiet-button" disabled={saving || !draft.trim()}>{saving ? 'Saving…' : 'Save question'}</button>
    <span role="status">{message}</span>
  </form>
}

export default function VisitPreparation({ user, patientId, revision = 0 }) {
  const [visits, setVisits] = useState([])
  const [status, setStatus] = useState('Loading visits…')
  const [reload, setReload] = useState(0)
  const patient = user.role === 'patient'
  useEffect(() => {
    const controller = new AbortController()
    setStatus('Loading visits…')
    fetch('/api/visits' + (patientId ? '?patient_id=' + encodeURIComponent(patientId) : ''), {
      signal: controller.signal, headers: { Authorization: 'Bearer ' + user.visit_token },
    }).then(r => { if (!r.ok) throw new Error(); return r.json() }).then(data => {
      if (!controller.signal.aborted) { setVisits(data.visits); setStatus('') }
    }).catch(() => { if (!controller.signal.aborted) setStatus('Could not load visits. Refresh to try again.') })
    return () => controller.abort()
  }, [user, patientId, revision, reload])
  return <section className="card full-span visit-card">
    <div className="result-heading"><h2><CalendarDays size={18} />{patient ? 'Prepare for your visit' : 'Patient questions & appointments'}</h2>
      <button className="quiet-button" onClick={() => setReload(v => v + 1)}>Refresh</button></div>
    {status || (!visits.length && 'No linked appointments yet.')}
    {!status && visits.map(visit => <article key={visit.id}>
      <h3>{patient ? visit.clinician_name || visit.specialty : 'Visit with ' + visit.patient_id}</h3>
      <p>{visit.specialty} · {new Date(visit.appointment_time).toLocaleString()}</p>
      {!patient && <p><strong>Patient question</strong><br />{visit.question || 'No question submitted.'}</p>}
      <p><strong>What to bring</strong><br />{visit.bring_items || 'No special instructions.'}</p>
      {patient && <PatientQuestion visit={visit} token={user.visit_token} />}
    </article>)}
  </section>
}
