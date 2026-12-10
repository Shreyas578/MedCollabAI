import React, { useEffect, useState } from 'react'

const labels = {
  need_info: 'Needs more information', info_reply: 'Information supplied',
  include: 'Included in plan', clarify: 'Clarification requested', defer: 'Deferred',
  clarification_reply: 'Clarification received',
}

function Thread({ item, recKey }) {
  return item.review.messages.filter(m => m.key === recKey).map((m, i) =>
    <p className="review-note" key={i}><strong>{labels[m.action]} · {m.author}</strong><br />{m.text}</p>)
}

function ReviewForm({ item, user, refresh, recKey = '', actions }) {
  const [action, choose] = useState(actions[0])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function submit(e) {
    e.preventDefault()
    const form = e.currentTarget
    const fields = Object.fromEntries(new FormData(form))
    setBusy(true)
    try {
      const res = await fetch('/api/opinions/' + item.id + '/review', {
        method: 'POST', headers: { Authorization: 'Bearer ' + user.visit_token, 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...fields, action, key: recKey, version: item.review.version }),
      })
      if (!res.ok) throw new Error((await res.json()).detail || 'Could not save.')
      form.reset()
      setMessage('Saved.')
      refresh()
    } catch (err) { setMessage(err.message) }
    finally { setBusy(false) }
  }
  const titles = { include: 'Include in plan', defer: 'Defer', clarify: 'Ask for clarification',
    info_reply: 'Supply requested information', need_info: 'Needs more information', clarification_reply: 'Reply to clarification' }
  return <form onSubmit={submit}>
    {actions.length > 1 && <label>Review decision<select value={action} onChange={e => choose(e.target.value)}>
      {actions.map(a => <option key={a} value={a}>{titles[a]}</option>)}</select></label>}
    {action !== 'defer' && <label key={action}>{{
      include: 'Patient instructions in plain language', clarify: 'What needs clarification?',
      info_reply: 'Reply or paste the requested report', need_info: 'Which information do you need?',
      clarification_reply: 'Clarification for the treating specialist',
    }[action]}<textarea name="text" required /></label>}
    {action === 'include' && <>
      <label>Task owner<select name="owner"><option value="patient">Patient</option><option value="clinic">Clinic</option></select></label>
      <label>Due date<input name="due" type="date" required /></label>
      <label>Patient portal email<input name="email" type="email" maxLength={120} defaultValue={item.plan_email || ''} readOnly={!!item.plan_email} required /></label>
    </>}
    {item.review.decisions[recKey]?.status === 'include' && action !== 'include' && <small>Saving this decision removes the task from the patient’s next steps.</small>}
    <button className="quiet-button" disabled={busy}>{action === 'include' ? 'Approve and share with patient' : titles[action]}</button>
    <span role="status">{message}</span>
  </form>
}

export function InformationExchange({ item, user, refresh }) {
  const incoming = item.recipient === user.specialty
  const action = incoming && !item.review.needs_info ? 'need_info' : !incoming && item.review.needs_info ? 'info_reply' : null
  return <section><h3>Information exchange</h3>
    <Thread item={item} recKey="" />
    {action && !item.answered_by && <details open={action === 'info_reply'}><summary>{incoming ? 'Request missing information' : 'Respond to information request'}</summary>
      <ReviewForm key={action} {...{item,user,refresh}} actions={[action]} /></details>}
  </section>
}

export function RecommendationReview({ item, user, refresh }) {
  const treating = item.sender === user.specialty
  return Object.entries(item.recommendations).map(([key, text]) => {
    const decision = item.review.decisions[key]
    return <section key={key}><small>{key.startsWith('medication') ? 'Medication suggestion' : 'Follow-up recommendation'}</small>
      <p><strong>{text}</strong></p>
      <p>{labels[decision?.status] || 'Awaiting treating clinician review'}</p>
      {decision?.status === 'include' && <p>{decision.instruction} · {decision.owner} · due {decision.due}</p>}
      <Thread item={item} recKey={key} />
      {treating ? <details><summary>Review recommendation</summary>
        <ReviewForm {...{item,user,refresh}} recKey={key} actions={['include','clarify','defer']} /></details>
        : decision?.status === 'clarify' && <ReviewForm {...{item,user,refresh}} recKey={key} actions={['clarification_reply']} />}
    </section>
  })
}

export function PatientNextSteps({user}) {
  const [tasks, setTasks] = useState([])
  const [message, setMessage] = useState('Loading next steps…')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let active = true
    fetch('/api/next-steps', {headers: {Authorization: 'Bearer ' + user.visit_token}})
      .then(r => { if (!r.ok) throw new Error(); return r.json() })
      .then(data => { if (active) { setTasks(data); setMessage(data.length ? '' : 'Your clinician-approved tasks will appear here.') } })
      .catch(() => { if (active) setMessage('Could not load the plan. Refresh to try again.') })
    return () => { active = false }
  }, [user, revision])
  return <section className="card visit-card"><div className="result-heading"><h2>Next steps</h2>
    <button className="quiet-button" onClick={() => setRevision(n => n+1)}>Refresh</button></div>
    {message || ['patient','clinic'].map(owner => <article key={owner}><h3>{owner === 'patient' ? 'For you to do' : 'Your clinic is arranging'}</h3>
      {tasks.some(t => t.owner === owner) ? tasks.filter(t => t.owner === owner).map(t => <div key={t.id}><p><strong>{t.instruction}</strong></p><small>Due {t.due} · Approved by {t.approved_by}</small></div>) : <p>No tasks assigned.</p>}
    </article>)}</section>
}
