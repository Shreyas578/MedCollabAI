import React, { useEffect, useState } from 'react'
import { RecommendationReview, InformationExchange } from './CarePlan.jsx'
import { MessagesSquare } from 'lucide-react'

async function consultApi(user, suffix = '', method = 'GET', payload) {
  const response = await fetch('/api/opinions' + suffix, {
    method,
    headers: { Authorization: 'Bearer ' + user.visit_token, 'Content-Type': 'application/json' },
    body: payload && JSON.stringify(payload),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not complete the request.')
  return data
}

function ConsultDetail({ item, user, refresh }) {
  const [record, setRecord] = useState(null)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let current = true
    consultApi(user, '/' + item.id + '/record')
      .then(data => { if (current) setRecord(data) })
      .catch(() => { if (current) setMessage('Could not load the shared record. Close and reopen to retry.') })
    return () => { current = false }
  }, [item.id, user])
  async function respond(e) {
    e.preventDefault()
    const fields = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(true)
    try {
      await consultApi(user, '/' + item.id, 'PUT', fields)
      setMessage('Opinion returned to ' + item.sender + '.')
      refresh()
    } catch (err) { setMessage(err.message) }
    finally { setBusy(false) }
  }
  return <div className="consult-detail">
    <p><strong>Question from {item.requested_by}</strong><br />{item.question}</p>
    {record ? <>
      <details><summary>Source document · {record.original_doc_name}</summary><p>{record.original_doc_text || 'No extracted text.'}</p></details>
      <details><summary>Shared clinical report</summary>{record.report_html
        ? <iframe sandbox="" title="Shared clinical report" srcDoc={record.report_html} />
        : <p>{record.summary_text || 'No report available.'}</p>}</details>
    </> : !message && <p>Loading shared record…</p>}
    <InformationExchange {...{item,user,refresh}} />
    {item.answered_by ? <section>
      <h3>Opinion from {item.answered_by}</h3><p>{item.opinion}</p>
      <strong>Recommended next steps</strong><p>{item.next_steps}</p>
      {item.medication && <><strong>Medication suggestions for treating clinician</strong><p>{item.medication}</p></>}
      <RecommendationReview {...{item,user,refresh}} />
    </section> : item.recipient === user.specialty && !item.review.needs_info && record && <form onSubmit={respond}>
      <label>Specialist opinion<textarea required name="opinion" /></label>
      <label>Recommended next steps (one per line)<textarea required name="next_steps" /></label>
      <label>Medication suggestions for treating clinician (optional, one per line)<textarea name="medication" /></label>
      <button className="quiet-button" disabled={busy}>Return opinion to {item.sender}</button>
    </form>}
    <p role="status">{message}</p>
  </div>
}

export default function SpecialistConsults({ user, selectedCase, specialties }) {
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(null)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = () => setRevision(n => n + 1)
  useEffect(() => {
    let current = true
    consultApi(user).then(data => { if (current) { setItems(data); setError('') } })
      .catch(() => { if (current) setError('Could not load consults. Refresh to try again.') })
    return () => { current = false }
  }, [user, revision])
  async function request(e) {
    e.preventDefault()
    const form = e.currentTarget
    const fields = Object.fromEntries(new FormData(form))
    setBusy(true)
    try {
      await consultApi(user, '', 'POST', { ...fields, case_id: selectedCase.id })
      form.reset()
      setMessage('Consult sent to ' + fields.recipient + '.')
      refresh()
    } catch (err) { setMessage(err.message) }
    finally { setBusy(false) }
  }
  function list(title, rows) {
    return <section><h3>{title}</h3>{rows.length ? rows.map(item =>
      <div key={item.id}>
        <button className="consult-item" aria-expanded={open === item.id} onClick={() => setOpen(open === item.id ? null : item.id)}>
          <strong>{item.patient_id}</strong><span>{item.sender} → {item.recipient}</span>
          <span className={'badge ' + (item.answered_by ? 'badge-ok' : 'badge-warn')}>{item.review.needs_info ? 'Needs more information' : Object.values(item.review.decisions).some(d => d.status === 'clarify') ? 'Clarification requested' : item.answered_by ? 'Opinion returned' : 'Awaiting opinion'}</span>
        </button>{open === item.id && <ConsultDetail item={item} user={user} refresh={refresh} />}
      </div>) : <p>No consults yet.</p>}</section>
  }
  return <section className="card consults">
    <div className="result-heading"><h2><MessagesSquare size={18} /> Specialist consults</h2><button className="quiet-button" onClick={refresh}>Refresh</button></div>
    {error && <p role="alert">{error}</p>}
    {list('Incoming requests', items.filter(i => i.recipient === user.specialty))}
    {selectedCase && <form key={selectedCase.id} onSubmit={request}>
      <h3>Request a second opinion for {selectedCase.patient_id}</h3>
      <label>Consulting department<select name="recipient" required defaultValue=""><option disabled value="">Choose a specialty</option>{specialties.filter(s => s !== user.specialty).map(s => <option key={s}>{s}</option>)}</select></label>
      <label>Clinical question<textarea required name="question" placeholder="What would you like the consulting specialist to review?" /></label>
      <small>The source document and clinical report will be shared with this department.</small>
      <button className="quiet-button" disabled={busy}>Send consult request</button>
    </form>}
    <p role="status">{message}</p>
    {selectedCase && <section><h3>Compare returned opinions</h3><div className="opinion-comparison">
      {items.filter(i => i.case_id === selectedCase.id && i.sender === user.specialty && i.answered_by).map(item =>
        <article key={item.id}><h3>{item.recipient}</h3><small>{item.answered_by}</small><p>{item.opinion}</p>
          <RecommendationReview {...{item,user,refresh}} /></article>)}
      {!items.some(i => i.case_id === selectedCase.id && i.answered_by) && <p>No returned opinions for this case yet.</p>}
    </div></section>}
    {list(selectedCase ? 'Sent for ' + selectedCase.patient_id : 'Sent requests',
      items.filter(i => i.sender === user.specialty && (!selectedCase || i.case_id === selectedCase.id)))}
  </section>
}
