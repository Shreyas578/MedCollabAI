import React, { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Activity, AlertTriangle, ArrowRight, CalendarDays, CheckCircle2, ClipboardList, FileText, GitMerge, HeartPulse, Layers, Phone, Search, Stethoscope, Users } from 'lucide-react'
import SpecialistConsults from './SpecialistConsults.jsx'
import { PatientNextSteps } from './CarePlan.jsx'
import VisitPreparation from './VisitPreparation.jsx'
import { AccessPortal, PortalHeader, WorkspaceTitle } from './Portal.jsx'

const Organ3DViewer = lazy(() => import('./Organ3DViewer.jsx'))

const SPECIALTIES = [
  'Cardiology',
  'Pulmonology',
  'Endocrinology',
  'Internal Medicine',
  'Emergency / Critical Care',
  'Neurology',
  'Radiology',
  'Gastroenterology',
  'Nephrology',
  'Ophthalmology',
  'Orthopedics',
  'Urology',
  'Hematology',
  'ENT / Otolaryngology',
  'Dermatology',
  'Obstetrics / Gynecology',
  'Psychiatry / Psychology',
  'Oncology',
  'Rheumatology',
  'Pediatrics / Neonatology',
  'Surgery',
  'Neurosurgery',
  'Physical Medicine / Rehab',
  'Allergy / Immunology',
]

export default function App() {
  const [user, setUser] = useState(null)
  const [specialistCases, setSpecialistCases] = useState([])
  const [casesError, setCasesError] = useState('')
  const [selectedCase, setSelectedCase] = useState(null)
  const [visitRevision, setVisitRevision] = useState(0)
  const [scheduling, setScheduling] = useState(false)
  const [apptTime, setApptTime] = useState('')
  const [smsStatusMsg, setSmsStatusMsg] = useState('')

  const [uploadedDocMeta, setUploadedDocMeta] = useState({ name: '', text: '' })
  const [patientPhone, setPatientPhone] = useState('+91')
  const [sendStatus, setSendStatus] = useState('')

  const [form, setForm] = useState({
    patient_id: 'PT-8841',
    age: 45,
    systolic_bp: 118,
    cholesterol: 175,
    fasting_glucose: 92,
    max_heart_rate: 78,
    hba1c: '',
    clinical_note: '62yo male with exertional chest tightness and mild dyspnea.',
    receiving_specialty: 'Auto',
    has_ecg: false,
    has_imaging: true,
  })

  const [analysis, setAnalysis] = useState(null)
  const [consultations, setConsultations] = useState([])
  const [consultNote, setConsultNote] = useState('')
  const [xrayResult, setXrayResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const viewerRef = useRef(null)

  const handleReportUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    let text = ''
    if (file.name.toLowerCase().endsWith('.pdf') || file.name.toLowerCase().endsWith('.docx')) {
      const fd = new FormData()
      fd.append('file', file)
      const res = await fetch('/api/parse-report', { method: 'POST', body: fd })
      const data = await res.json()
      text = data.text || ''
      if (data.xray_result) {
        setXrayResult(data.xray_result)
      }
    } else {
      text = await file.text()
    }
    setUploadedDocMeta({ name: file.name, text })
    try {
      const parsed = JSON.parse(text)
      setForm((prev) => ({ ...prev, ...parsed }))
      return
    } catch {
      const grab = (re) => {
        const m = text.match(re)
        if (!m) return undefined
        const val = m.slice(1).find((g) => g !== undefined)
        return val ? Number(val) : undefined
      }
      const absIdx = text.search(/case presentation|abstract/i)
      const noteSlice = (absIdx >= 0 ? text.slice(absIdx) : text).replace(/\s+/g, ' ').trim().slice(0, 800)
      setForm((prev) => ({
        ...prev,
        age: grab(/(?:age[:\s]+(\d+)|(\d+)[-\s]*year[-\s]*old|(\d+)\s*yo)/i) ?? prev.age,
        systolic_bp: grab(/(?:bp|systolic[_\s]*bp)[:\s]+(\d+(?:\.\d+)?)/i) ?? prev.systolic_bp,
        cholesterol: grab(/chol(?:esterol)?[:\s]+(\d+(?:\.\d+)?)/i) ?? prev.cholesterol,
        fasting_glucose: grab(/(?:glucose|fasting[_\s]*glucose)[:\s]+(\d+(?:\.\d+)?)/i) ?? prev.fasting_glucose,
        max_heart_rate: grab(/(?:hr|heart[_\s]*rate|max[_\s]*heart[_\s]*rate)[:\s]+(\d+(?:\.\d+)?)/i) ?? prev.max_heart_rate,
        hba1c: grab(/hba1c[:\s]+(\d+(?:\.\d+)?)/i) ?? prev.hba1c,
        clinical_note: noteSlice || prev.clinical_note,
      }))
    }
  }

  const handleXrayUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    const fd = new FormData()
    fd.append('file', file)
    try {
      const res = await fetch('/api/xray', { method: 'POST', body: fd })
      const data = await res.json()
      setXrayResult(data)
    } catch (err) {
      console.error('X-ray upload error:', err)
    }
  }

  const downloadReport = () => {
    if (!analysis) return
    const snap = viewerRef.current?.captureReportSnapshots?.() || { shots: [], flaggedParts: [] }
    const shots = snap.shots || []
    const flaggedList = (snap.flaggedParts || []).slice(0, 8).join(', ') || 'Primary anatomical structures'
    const viewLabels = [
      '1. Front Anatomical View (Affected Parts Highlighted)',
      '2. Isometric 3/4 View (Affected Parts Highlighted)',
      `3. Isolated Affected Sub-Parts Only — ${flaggedList}`,
    ]
    const organImgsHtml = shots.length
      ? `<div class="box"><h3>3D Affected Organ Snapshots — ${analysis.receiving_specialty} Focus</h3>
         <p style="font-size:12px;color:#526B67"><strong>Flagged Sub-Parts:</strong> ${flaggedList} (highlighted in amber-gold for specialist review).</p>
         <div style="display:flex;gap:14px;flex-wrap:wrap">${shots.map((s, i) => `<div><div style="font-size:11px;font-weight:bold;margin-bottom:4px;max-width:420px">${viewLabels[i] || 'View'}</div><img src="${s}" /></div>`).join('')}</div></div>`
      : ''

    const shapBarsHtml = (analysis.shap_explanation || []).map((s) => {
      const pct = Math.min(Math.abs(s.shap_contribution) * 45, 100)
      const col = s.shap_contribution >= 0 ? '#00BFA5' : '#F59E0B'
      return `<div style="margin:6px 0;font-size:12px">
        <div style="display:flex;justify-content:space-between"><span>${s.feature}</span><strong>${s.shap_contribution >= 0 ? '+' : ''}${s.shap_contribution}</strong></div>
        <div style="height:8px;background:#E2ECEA;border-radius:4px"><div style="width:${pct}%;height:100%;background:${col};border-radius:4px"></div></div>
      </div>`
    }).join('')

    const rankBarsHtml = (analysis.specialty_rankings || []).map((r) => `
      <div style="margin:6px 0;font-size:12px">
        <div style="display:flex;justify-content:space-between"><span>#${r.rank} ${r.suggested_specialty}</span><strong>${(r.support_score * 100).toFixed(1)}%</strong></div>
        <div style="height:8px;background:#E2ECEA;border-radius:4px"><div style="width:${(r.support_score * 100).toFixed(1)}%;height:100%;background:#007A78;border-radius:4px"></div></div>
      </div>`).join('')

    const jsdBarsHtml = (analysis.consensus?.pairwise_divergence || []).map((d) => {
      const pct = Math.min(d.js_divergence * 200, 100)
      const col = d.js_divergence >= 0.25 ? '#EF4444' : '#00BFA5'
      return `<div style="margin:6px 0;font-size:12px">
        <div style="display:flex;justify-content:space-between"><span>${d.pair}</span><strong>JSD: ${d.js_divergence}</strong></div>
        <div style="height:8px;background:#E2ECEA;border-radius:4px"><div style="width:${pct}%;height:100%;background:${col};border-radius:4px"></div></div>
      </div>`
    }).join('')

    const ecgHtml = analysis.ecg_waveform?.length
      ? `<div class="box"><h3>Streamed MIT-BIH ECG Lead-I Waveform</h3>
         <svg viewBox="0 0 600 70" style="width:100%;height:70px;background:#0F172A;border-radius:6px">
           <polyline fill="none" stroke="#00BFA5" stroke-width="1.8" points="${analysis.ecg_waveform.map((v, i) => `${(i / (analysis.ecg_waveform.length - 1)) * 600},${64 - v * 56}`).join(' ')}" />
         </svg></div>`
      : ''
    const colors = ['#007A78', '#00BFA5', '#38BDF8', '#F59E0B']
    let offset = 0
    const donutSlices = (analysis.specialty_rankings || []).map((r, i) => {
      const pct = r.support_score * 100
      const dash = `${pct} ${100 - pct}`
      const slice = `<circle r="15.915" cx="21" cy="21" fill="transparent" stroke="${colors[i % colors.length]}" stroke-width="6" stroke-dasharray="${dash}" stroke-dashoffset="${-offset}" />`
      offset += pct
      return slice
    }).join('')
    const donutHtml = `<svg width="110" height="110" viewBox="0 0 42 42" style="flex-shrink:0">${donutSlices}</svg>`

    const html = `<!doctype html><html><head><title>MedCollab AI Report - ${analysis.patient_id}</title>
      <style>body{font-family:'Segoe UI',Arial,sans-serif;padding:32px;color:#102A27;max-width:960px;margin:auto;background:#F8FBFA}
      h1{color:#0B2B26;border-bottom:3px solid #00BFA5;padding-bottom:8px;display:flex;justify-content:space-between;align-items:center}
      .print-btn{background:#007A78;color:#fff;border:none;padding:8px 14px;border-radius:6px;cursor:pointer;font-size:13px}
      @media print{.print-btn{display:none}}
      .warn{background:#FFF8E6;border-left:4px solid #F59E0B;padding:10px;margin:12px 0;font-size:13px}
      .box{background:#fff;border:1px solid #D5E3E0;border-radius:10px;padding:16px;margin:14px 0;box-shadow:0 1px 3px rgba(0,0,0,0.04)}
      img{max-width:420px;border-radius:8px;border:1px solid #D5E3E0}</style></head><body>
      <h1><span>MedCollab AI — Decision Support Report</span><button class="print-btn" onclick="window.print()">Print / Save PDF</button></h1>
      <div class="warn"><strong>DECISION SUPPORT ONLY:</strong> ${analysis.disclaimer}</div>
      <p><strong>Patient ID:</strong> ${analysis.patient_id} | <strong>Receiving Specialty:</strong> ${analysis.receiving_specialty}</p>
      ${organImgsHtml}
      ${ecgHtml}
      ${xrayResult ? `<div class="box"><h3>Chest X-Ray / Imaging — Original &amp; Saliency Highlighted</h3><p><strong>${xrayResult.finding_flag}</strong> (${(xrayResult.thoracic_flag_score * 100).toFixed(1)}%)</p><div style="display:flex;gap:14px;flex-wrap:wrap">${xrayResult.original_data_url ? `<div><div style="font-size:11px;font-weight:bold;margin-bottom:4px">Original Image</div><img src="${xrayResult.original_data_url}" /></div>` : ''}<div><div style="font-size:11px;font-weight:bold;margin-bottom:4px">Highlighted Affected Region (Phase 4 Saliency)</div><img src="${xrayResult.heatmap_data_url}" /></div></div></div>` : ''}
      <div class="box"><h3>1. Missing-Info & Workup Flags (${Math.round(analysis.missing_info.completeness_score * 100)}% Complete)</h3>
      <p>${analysis.missing_info.suggested_workup_flags.join('<br/>') || 'All critical fields present.'}</p></div>
      <div class="box"><h3>2. Ranked Specialty Consults & SHAP Drivers</h3>
      <div style="display:flex;gap:20px;align-items:center">${donutHtml}<div style="flex:1">${rankBarsHtml}</div></div>
      <h4 style="margin-top:12px;font-size:13px;color:#007A78">SHAP Feature Attributions (Explanation Only)</h4>
      ${shapBarsHtml}</div>
      <div class="box"><h3>3. Cross-Modality Consensus & Divergence Chart</h3>
      <p><strong>Status:</strong> ${analysis.consensus?.consensus_status} (Mean JSD: ${analysis.consensus?.mean_js_divergence})<br/>
      ${analysis.consensus?.collaboration_recommendation}</p>
      ${jsdBarsHtml}</div>
      <div class="box"><h3>4. Specialty-Aware Summary & Suggested Precautions</h3>
      <pre style="white-space:pre-wrap;font-family:inherit">${analysis.specialty_aware_summary || ''}</pre>
      <p><em>Suggested Precautions (For Clinician Review):</em> Verify missing labs/imaging flagged above, correlate with physical exam, and consider multi-specialty review if cross-modality disagreement is flagged.</p></div>
      <div class="box"><h3>5. Retrieved Similar Cases (FAISS) & PubMed Evidence</h3>
      <p>${(analysis.similar_cases || []).map((c) => `${c.case_id} (${c.primary_consult}, sim: ${c.similarity_score})`).join('<br/>')}</p>
      <p>${(analysis.pubmed_evidence || []).map((p) => `PMID ${p.pmid}: ${p.title}`).join('<br/>') || 'No PubMed abstracts fetched.'}</p></div>
      </body></html>`
    const win = window.open('', '_blank')
    if (win) {
      win.document.write(html)
      win.document.close()
    }
    return html
  }

  const sendCaseToSpecialist = async () => {
    if (!analysis) return
    const targetSpec = form.receiving_specialty !== 'Auto'
      ? form.receiving_specialty
      : (analysis.specialty_rankings?.[0]?.suggested_specialty || 'Cardiology')
    const organMap = { Cardiology: 'heart', Pulmonology: 'lungs', Radiology: 'lungs', Neurology: 'brain', Endocrinology: 'pancreas' }
    const snap = viewerRef.current?.captureReportSnapshots?.() || { shots: [] }
    const fullReportHtml = `<!doctype html><html><body style="font-family:Arial,sans-serif;padding:16px;color:#102A27">
      ${(snap.shots || []).map((s, i) => `<img src="${s}" style="max-width:260px;margin:4px;border-radius:6px;border:1px solid #D5E3E0" />`).join('')}
      ${xrayResult ? `<div><h4>X-Ray Original &amp; Saliency</h4><img src="${xrayResult.original_data_url || ''}" style="max-width:200px;margin:4px" /><img src="${xrayResult.heatmap_data_url}" style="max-width:200px;margin:4px" /></div>` : ''}
      <pre style="white-space:pre-wrap;font-family:inherit;font-size:13px">${analysis.specialty_aware_summary || ''}</pre>
    </body></html>`
    const res = await fetch('/api/cases', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        patient_id: form.patient_id,
        patient_phone: patientPhone,
        specialty: targetSpec,
        organ_key: organMap[targetSpec] || 'heart',
        original_doc_name: uploadedDocMeta.name || 'Manual Intake',
        original_doc_text: uploadedDocMeta.text || form.clinical_note,
        report_html: fullReportHtml,
        summary_text: analysis.specialty_aware_summary || '',
      }),
    })
    const data = await res.json()
    if (data.ok) setSendStatus(`Sent ${form.patient_id} to ${targetSpec} Specialist Dashboard!`)
  }

  async function authenticate(endpoint, credentials) {
    let data
    try {
      const response = await fetch('/api/' + endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(credentials),
      })
      data = await response.json()
    } catch {
      throw new Error('The clinical service is unavailable. Please try again.')
    }
    if (!data.ok || !data.user) throw new Error(data.error || 'Unable to access the workspace.')
    setSelectedCase(null)
    setSpecialistCases([])
    setCasesError('')
    setUser({ ...data.user, visit_token: data.visit_token })
  }

  const handleScheduleAppointment = async (e) => {
    e.preventDefault()
    if (!selectedCase || !apptTime) return
    const fields = new FormData(e.currentTarget)
    setScheduling(true)
    try {
      const res = await fetch('/api/appointments', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + user.visit_token },
        body: JSON.stringify({
          patient_id: selectedCase.patient_id, patient_phone: selectedCase.patient_phone || '',
          specialty: user.specialty, appointment_time: apptTime,
          patient_email: fields.get('patient_email'), bring_items: fields.get('bring_items'),
        }),
      })
      if (!res.ok) throw new Error()
      const data = await res.json()
      setSmsStatusMsg(data.sms_status || 'Appointment scheduled.')
      setVisitRevision(n => n + 1)
      setApptTime('')
    } catch { setSmsStatusMsg('Could not schedule the appointment. Please try again.') }
    finally { setScheduling(false) }
  }

  const applyPreset = (preset) => {
    if (preset === 'cardiac') {
      setForm({
        patient_id: 'PT-8841', age: 62, systolic_bp: 158, cholesterol: 264,
        fasting_glucose: 112, max_heart_rate: 138, hba1c: '',
        clinical_note: '62yo male with substernal chest tightness radiating to left arm and mild dyspnea.',
        receiving_specialty: 'Cardiology', has_ecg: true, has_imaging: true,
      })
    } else if (preset === 'endo') {
      setForm({
        patient_id: 'PT-9012', age: 51, systolic_bp: 134, cholesterol: 210,
        fasting_glucose: 215, max_heart_rate: 96, hba1c: 9.4,
        clinical_note: '51yo female with polyuria, polydipsia, fatigue, and poorly controlled glycemia.',
        receiving_specialty: 'Endocrinology', has_ecg: false, has_imaging: false,
      })
    } else if (preset === 'pulm') {
      setForm({
        patient_id: 'PT-7734', age: 68, systolic_bp: 126, cholesterol: 185,
        fasting_glucose: 98, max_heart_rate: 118, hba1c: 5.8,
        clinical_note: '68yo male with chronic productive cough, wheezing, and progressive exertional dyspnea.',
        receiving_specialty: 'Pulmonology', has_ecg: true, has_imaging: true,
      })
    }
  }

  const runAnalysis = async (e) => {
    if (e) e.preventDefault()
    setLoading(true)
    try {
      const payload = {
        ...form,
        age: Number(form.age) || null,
        systolic_bp: Number(form.systolic_bp) || null,
        cholesterol: Number(form.cholesterol) || null,
        fasting_glucose: Number(form.fasting_glucose) || null,
        max_heart_rate: Number(form.max_heart_rate) || null,
        hba1c: form.hba1c === '' ? null : Number(form.hba1c),
      }
      const res = await fetch('/api/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!res.ok) throw new Error(`API ${res.status}`)
      const data = await res.json()
      setAnalysis(data)
    } catch (err) {
      console.error('Analysis error:', err)
      setAnalysis({ error: 'Backend API unavailable or returned an error. Ensure uvicorn is running on port 8000.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!user) return
    if (user.role === 'specialist') {
      let active = true
      fetch(`/api/cases/${encodeURIComponent(user.specialty)}`)
        .then(r => { if (!r.ok) throw new Error(); return r.json() })
        .then(data => { if (active) setSpecialistCases(data.cases || []) })
        .catch(() => { if (active) setCasesError('Assigned cases could not be loaded.') })
      return () => { active = false }
    }
    if (user.role === 'patient') return
    fetch('/api/consultations')
      .then(r => r.json())
      .then(data => setConsultations(data.consultations || []))
      .catch(() => {})
    runAnalysis()
  }, [user])

  const submitConsultation = async (e) => {
    e.preventDefault()
    if (!consultNote.trim()) return
    const targetSpec = form.receiving_specialty !== 'Auto'
      ? form.receiving_specialty
      : (analysis?.specialty_rankings?.[0]?.suggested_specialty || 'Cardiology')
    const res = await fetch('/api/consultations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        patient_id: form.patient_id,
        from_specialty: 'Internal Medicine',
        to_specialty: targetSpec,
        note: consultNote,
      }),
    })
    const data = await res.json()
    setConsultations(data.consultations || [])
    setConsultNote('')
  }

  if (!user) {
    return <AccessPortal specialties={SPECIALTIES}
      onLogin={credentials => authenticate('login', credentials)}
      onSignup={credentials => authenticate('signup', credentials)}
      patientId={form.patient_id} onPatientId={patient_id => setForm(prev => ({ ...prev, patient_id }))}
      phone={patientPhone} onPhone={setPatientPhone} />
  }

  const header = <PortalHeader user={user} onLogout={() => setUser(null)} />
  const viewerFallback = <div className="card full-span" role="status">Loading anatomy viewer…</div>

  if (user.role === 'patient') {
    return (
      <div>
        {header}
        <main className="workspace-body">
          <WorkspaceTitle section="Patient" title="Patient portal">Your profile and appointment notifications.</WorkspaceTitle>
          <PatientNextSteps user={user} />
          <VisitPreparation user={user} />
          <section className="card patient-card">
            <h2><Users size={18} /> Patient profile</h2>
            <dl className="profile-fields"><div><dt>Name</dt><dd>{user.name}</dd></div><div><dt>Portal email</dt><dd>{user.email}</dd></div></dl>
          </section>
        </main>
      </div>
    )
  }

  if (user.role === 'specialist') {
    return (
      <div>
        {header}
        <main className="workspace-body">
          <WorkspaceTitle section="Specialist" title={user.specialty + ' workspace'}>Review referred patients and schedule follow-up care.</WorkspaceTitle>
          <div className="card" style={{ marginBottom: '1.25rem' }}>
            <h2><Users size={18} /> Assigned patients <span className="count">{specialistCases.length}</span></h2>
            <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
              {specialistCases.length === 0 ? (
                <p style={{ fontSize: '0.88rem', color: 'var(--text-muted)' }}>{casesError || 'Cases referred to your specialty will appear here.'}</p>
              ) : specialistCases.map((c) => (
                <button type="button" key={c.id} className="case-choice" aria-pressed={selectedCase?.id === c.id}
                  onClick={() => { setSelectedCase(c); setSmsStatusMsg(''); setApptTime('') }}>
                  <FileText size={17} /><span><strong>{c.patient_id}</strong><small>{c.original_doc_name}</small></span><ArrowRight size={15} />
                </button>
              ))}
            </div>
          </div>

          <SpecialistConsults key={selectedCase?.id || 0} user={user} selectedCase={selectedCase} specialties={SPECIALTIES} />
          {selectedCase && (
            <div className="results-grid" key={selectedCase.id}>
              <VisitPreparation user={user} patientId={selectedCase.patient_id} revision={visitRevision} />
              <div className="card">
                <h2><FileText size={18} /> Source document · {selectedCase.original_doc_name}</h2>
                <pre style={{ whiteSpace: 'pre-wrap', fontSize: '0.82rem', fontFamily: 'inherit', maxHeight: '260px', overflowY: 'auto' }}>
                  {selectedCase.original_doc_text}
                </pre>
              </div>
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                  <h2 style={{ marginBottom: 0 }}><CheckCircle2 size={18} /> Specialist report</h2>
                  <div style={{ display: 'flex', gap: '0.4rem' }}>
                    <button
                      type="button"
                      onClick={() => {
                        const blob = new Blob([selectedCase.original_doc_text || ''], { type: 'text/plain;charset=utf-8' })
                        const url = URL.createObjectURL(blob)
                        const a = document.createElement('a')
                        a.href = url
                        a.download = selectedCase.original_doc_name || `${selectedCase.patient_id}_original.txt`
                        a.click()
                        URL.revokeObjectURL(url)
                      }}
                      style={{ fontSize: '0.75rem', padding: '0.3rem 0.6rem', background: '#0B2B26', color: '#fff', border: 'none', borderRadius: '5px', cursor: 'pointer' }}
                    >
                      Download Original
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        const win = window.open('', '_blank')
                        if (win) {
                          win.document.write(selectedCase.report_html || `<pre>${selectedCase.summary_text}</pre>`)
                          win.document.close()
                          win.print()
                        }
                      }}
                      style={{ fontSize: '0.75rem', padding: '0.3rem 0.6rem', background: '#007A78', color: '#fff', border: 'none', borderRadius: '5px', cursor: 'pointer' }}
                    >
                      Export / Save PDF
                    </button>
                  </div>
                </div>
                <iframe
                  title="Specialist Report"
                  srcDoc={selectedCase.report_html || `<pre>${selectedCase.summary_text}</pre>`}
                  style={{ width: '100%', height: '320px', border: '1px solid var(--border-subtle)', borderRadius: '6px' }}
                />
              </div>
              <Suspense fallback={viewerFallback}><Organ3DViewer affectedSpecialty={user.specialty} shapExplanation={[]} /></Suspense>
              <div className="card full-span">
                <h2><CalendarDays size={18} /> Schedule an appointment</h2>
                <form onSubmit={handleScheduleAppointment} style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap' }}>
                  <label className="visit-field">Patient portal email<input type="email" name="patient_email" maxLength={120} required /></label>
                  <label className="visit-field">What should the patient bring?<textarea name="bring_items" rows={2} maxLength={1500} placeholder="e.g. Your previous ECG report" /></label>
                  <input aria-label="Appointment date and time" type="datetime-local" value={apptTime} onChange={(e) => setApptTime(e.target.value)} required style={{ padding: '0.45rem', borderRadius: '6px', border: '1px solid var(--border-subtle)' }} />
                  <button type="submit" disabled={scheduling} style={{ padding: '0.5rem 1rem', background: 'var(--plum)', color: '#fff', border: 'none', borderRadius: '6px', fontWeight: 600, cursor: 'pointer' }}>
                    Schedule &amp; Send SMS ({selectedCase.patient_phone || 'No Phone'})
                  </button>
                  {smsStatusMsg && <span className="badge badge-ok">{smsStatusMsg}</span>}
                </form>
              </div>
            </div>
          )}
        </main>
      </div>
    )
  }

  return (
    <div>
      {header}
      <main className="workspace-body">
      <WorkspaceTitle section="Diagnostics" title="Diagnostic workspace">Review patient records, compare evidence, and coordinate specialist care.</WorkspaceTitle>
      <div className="disclaimer-banner"><AlertTriangle size={16} /><span><strong>Decision support only.</strong> Statistical flags and specialty rankings require clinician review and do not constitute a diagnosis.</span></div>
      {analysis && !analysis.error && (
        <div className="metrics-grid">
          {[
            [ClipboardList, 'Record completeness', Math.round(analysis.missing_info.completeness_score * 100) + '%'],
            [Stethoscope, 'Primary consult', analysis.specialty_rankings?.[0]?.suggested_specialty || '—'],
            [GitMerge, 'Consensus status', analysis.consensus?.consensus_status?.replaceAll('_', ' ').toLowerCase() || '—'],
            [Layers, 'Active modalities', (2 + Number(form.has_ecg) + Number(form.has_imaging)) + ' / 4'],
          ].map(([Icon, label, value]) => <div className="metric" key={label}><div><Icon size={16} />{label}</div><strong>{value}</strong></div>)}
        </div>
      )}
      <div className="container">

        {/* Left: Patient intake */}
        <section className="card">
          <h2><Activity size={18} /> Patient intake</h2>
          <div className="form-group" style={{ marginBottom: '0.75rem' }}>
            <label htmlFor="intake-upload-patient-report">Upload patient report</label>
            <input id="intake-upload-patient-report" type="file" accept=".pdf,.docx,.txt,.json,.csv" onChange={handleReportUpload} />
          </div>
          <div className="preset-list"><span>Case presets</span>
            {[['cardiac', 'Acute chest pain'], ['endo', 'Uncontrolled diabetes'], ['pulm', 'Respiratory distress']].map(([id, label]) =>
              <button type="button" key={id} onClick={() => applyPreset(id)}>{label}</button>)}
          </div>
          <form onSubmit={runAnalysis}>
            <div className="grid-2">
              <div className="form-group">
                <label htmlFor="intake-patient-id">Patient ID</label>
                <input id="intake-patient-id" value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="intake-patient-phone-for-sms">Patient Phone (for SMS)</label>
                <input id="intake-patient-phone-for-sms" value={patientPhone} onChange={(e) => setPatientPhone(e.target.value)} />
              </div>
              <div className="form-group">
                <label htmlFor="intake-age">Age</label>
                <input id="intake-age" type="number" value={form.age} onChange={(e) => setForm({ ...form, age: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="intake-systolic-bp-mmhg">Systolic BP (mmHg)</label>
                <input id="intake-systolic-bp-mmhg" type="number" value={form.systolic_bp} onChange={(e) => setForm({ ...form, systolic_bp: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="intake-cholesterol-mg-dl">Cholesterol (mg/dL)</label>
                <input id="intake-cholesterol-mg-dl" type="number" value={form.cholesterol} onChange={(e) => setForm({ ...form, cholesterol: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="intake-fasting-glucose">Fasting Glucose</label>
                <input id="intake-fasting-glucose" type="number" value={form.fasting_glucose} onChange={(e) => setForm({ ...form, fasting_glucose: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="intake-max-heart-rate-bpm">Max Heart Rate (bpm)</label>
                <input id="intake-max-heart-rate-bpm" type="number" value={form.max_heart_rate} onChange={(e) => setForm({ ...form, max_heart_rate: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="intake-hba-c">HbA1c (%)</label>
                <input id="intake-hba-c" type="number" step="0.1" value={form.hba1c} onChange={(e) => setForm({ ...form, hba1c: e.target.value })} />
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="intake-receiving-specialty">Receiving specialty</label>
              <select id="intake-receiving-specialty" value={form.receiving_specialty} onChange={(e) => setForm({ ...form, receiving_specialty: e.target.value })}>
                <option value="Auto">Auto (Model&apos;s #1 Ranked Specialist)</option>
                {SPECIALTIES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="intake-clinical-note">Clinical note</label>
              <textarea id="intake-clinical-note" rows={3} value={form.clinical_note} onChange={(e) => setForm({ ...form, clinical_note: e.target.value })} />
            </div>

            <div className="grid-2" style={{ marginBottom: '0.75rem', fontSize: '0.85rem' }}>
              <label><input type="checkbox" checked={form.has_ecg} onChange={(e) => setForm({ ...form, has_ecg: e.target.checked })} /> Include 12-lead ECG</label>
              <label><input type="checkbox" checked={form.has_imaging} onChange={(e) => setForm({ ...form, has_imaging: e.target.checked })} /> Include chest X-ray</label>
            </div>

            {form.has_imaging && (
              <div className="form-group">
                <label htmlFor="intake-upload-chest-x-ray">Upload chest X-ray</label>
                <input id="intake-upload-chest-x-ray" type="file" accept="image/*" onChange={handleXrayUpload} />
              </div>
            )}

            <button className="btn-primary" type="submit" disabled={loading}>
              {loading ? 'Running Multimodal Pipeline...' : 'Run Decision-Support Pipeline'}
            </button>
          </form>
        </section>

        {/* Right: 5-Phase Outputs */}
        <section className="results-grid">
          {/* Missing-Info Detector */}
          <div className="card">
            <div className="result-heading">
              <h2><ClipboardList size={18} /> Record review</h2>
              {analysis && !analysis.error && (
                <div style={{ display: 'flex', gap: '0.4rem' }}>
                  <button type="button" onClick={sendCaseToSpecialist} style={{ fontSize: '0.75rem', padding: '0.3rem 0.6rem', background: 'var(--plum)', color: '#fff', border: 'none', borderRadius: '5px', cursor: 'pointer' }}>
                    Send to Specialist
                  </button>
                  <button type="button" onClick={downloadReport} style={{ fontSize: '0.75rem', padding: '0.3rem 0.6rem', background: 'var(--ink)', color: '#fff', border: 'none', borderRadius: '5px', cursor: 'pointer' }}>
                    Export Report
                  </button>
              </div>
              )}
            </div>
            {sendStatus && <div className="badge badge-ok" style={{ marginBottom: '0.5rem' }}>{sendStatus}</div>}
            {analysis?.error ? (
              <span className="badge badge-warn">{analysis.error}</span>
            ) : analysis?.missing_info ? (
              <>
                <p style={{ fontSize: '0.9rem', marginBottom: '0.5rem' }}>
                  Record Completeness: <strong>{Math.round(analysis.missing_info.completeness_score * 100)}%</strong>
                </p>
                {analysis.missing_info.suggested_workup_flags.length === 0 ? (
                  <span className="badge badge-ok">All critical fields present</span>
                ) : (
                  <ul style={{ paddingLeft: '1.2rem', fontSize: '0.85rem', color: '#92400E' }}>
                    {analysis.missing_info.suggested_workup_flags.map((flag, i) => <li key={i}>{flag}</li>)}
                  </ul>
                )}
              </>
            ) : <p>Loading...</p>}
          </div>

          {/* Specialty Ranker + SHAP */}
          <div className="card">
            <h2><CheckCircle2 size={18} /> Specialty rankings & drivers</h2>
            {analysis?.specialty_rankings?.map((r) => (
              <div className="rank-row" key={r.rank}>
                <span><strong>#{r.rank}</strong> {r.suggested_specialty}</span>
                <span className="badge badge-ok">{(r.support_score * 100).toFixed(1)}%</span>
              </div>
            ))}
            {analysis?.shap_explanation?.length > 0 && (
              <div style={{ marginTop: '0.75rem' }}>
                <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
                  Top SHAP Feature Attributions (Explanation Only)
              </div>
                {analysis.shap_explanation.map((s) => {
                  const pct = Math.min(Math.abs(s.shap_contribution) * 45, 100)
                  const pos = s.shap_contribution >= 0
                  return (
                    <div key={s.feature} style={{ marginBottom: '0.35rem', fontSize: '0.78rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span>{s.feature}</span>
                        <span style={{ color: pos ? '#065F46' : '#92400E', fontWeight: 600 }}>
                          {pos ? '+' : ''}{s.shap_contribution}
                        </span>
              </div>
                      <div style={{ height: '5px', background: '#E2ECEA', borderRadius: '3px', overflow: 'hidden', marginTop: '2px' }}>
                        <div style={{ width: `${pct}%`, height: '100%', background: pos ? '#00BFA5' : '#F59E0B' }} />
              </div>
              </div>
                  )
                })}
              </div>
            )}
          </div>

          <Suspense fallback={viewerFallback}><Organ3DViewer
            ref={viewerRef}
            affectedSpecialty={form.receiving_specialty !== 'Auto' ? form.receiving_specialty : analysis?.specialty_rankings?.[0]?.suggested_specialty}
            shapExplanation={analysis?.shap_explanation || []}
          /></Suspense>

          {form.has_ecg && analysis?.ecg_waveform?.length > 0 && (
            <div className="card full-span">
              <h2><HeartPulse size={18} /> MIT-BIH ECG · Lead I</h2>
              <svg viewBox="0 0 600 80" style={{ width: '100%', height: '80px', background: '#0F172A', borderRadius: '6px' }}>
                <polyline
                  fill="none"
                  stroke="#00BFA5"
                  strokeWidth="1.8"
                  points={analysis.ecg_waveform
                    .map((v, i) => `${(i / (analysis.ecg_waveform.length - 1)) * 600},${72 - v * 64}`)
                    .join(' ')}
                />
              </svg>
            </div>
          )}

          {/* Explainable Consensus Engine */}
          <div className="card full-span">
            <h2><GitMerge size={18} /> Cross-modality consensus</h2>
            {analysis?.consensus && (
              <div>
                <div style={{ display: 'flex', gap: '1rem', alignItems: 'center', marginBottom: '0.75rem' }}>
                  <span className={`badge ${analysis.consensus.consensus_status === 'ALIGNED' ? 'badge-ok' : 'badge-warn'}`}>
                    {analysis.consensus.consensus_status}
                  </span>
                  <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                    Mean JS Divergence: <strong>{analysis.consensus.mean_js_divergence}</strong>
                  </span>
              </div>
                <p style={{ fontSize: '0.9rem', marginBottom: '0.75rem' }}>{analysis.consensus.collaboration_recommendation}</p>
                <div className="grid-2">
                  {Object.entries(analysis.consensus.top_pick_per_branch || {}).map(([branch, pick]) => (
                    <div key={branch} style={{ fontSize: '0.83rem', padding: '0.4rem 0.6rem', background: '#F4F8F7', borderRadius: '6px' }}>
                      <strong>{branch}:</strong> {pick}
              </div>
                  ))}
              </div>
              </div>
            )}
          </div>

          {/* Specialty-Aware Summary & RAG */}
          <div className="card">
            <h2><FileText size={18} /> Clinical summary & evidence</h2>
            <pre style={{ whiteSpace: 'pre-wrap', fontSize: '0.82rem', fontFamily: 'inherit', color: 'var(--text-main)', marginBottom: '0.75rem' }}>
              {analysis?.specialty_aware_summary || 'Run pipeline to generate summary.'}
            </pre>
            {analysis?.pubmed_evidence?.length > 0 && (
              <div style={{ borderTop: '1px solid #EEF4F3', paddingTop: '0.6rem' }}>
                <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--teal-primary)', marginBottom: '0.35rem' }}>
                  Live PubMed Grounding
              </div>
                {analysis.pubmed_evidence.map((art) => (
                  <div key={art.pmid} style={{ fontSize: '0.78rem', marginBottom: '0.4rem' }}>
                    <a href={`https://pubmed.ncbi.nlm.nih.gov/${art.pmid}/`} target="_blank" rel="noreferrer" style={{ color: 'var(--plum)', fontWeight: 600 }}>
                      PMID {art.pmid}
                    </a>: {art.title}
              </div>
                ))}
              </div>
            )}
          </div>

          {/* Similar Cases & Timeline */}
          <div className="card">
            <h2><Search size={18} /> Similar cases & consultations</h2>
            <div style={{ marginBottom: '1rem' }}>
              {analysis?.similar_cases?.map((c) => (
                <div key={c.case_id} className="rank-row">
                  <span><strong>{c.case_id}</strong> — {c.primary_consult}</span>
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>sim: {c.similarity_score}</span>
              </div>
              ))}
            </div>
            <h3 style={{ fontSize: '0.88rem', color: 'var(--teal-primary)', marginBottom: '0.5rem' }}>Chronological Consultations</h3>
            <form onSubmit={submitConsultation} style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem' }}>
              <input
                placeholder={`Request ${form.receiving_specialty} consult...`}
                value={consultNote}
                onChange={(e) => setConsultNote(e.target.value)}
                style={{ flex: 1, padding: '0.4rem 0.6rem', border: '1px solid var(--border-subtle)', borderRadius: '6px', fontSize: '0.83rem' }}
              />
              <button type="submit" style={{ padding: '0.4rem 0.75rem', background: 'var(--teal-primary)', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer', fontSize: '0.82rem' }}>
                Send
              </button>
            </form>
            {consultations.map((c) => (
              <div className="timeline-item" key={c.id}>
                <div className="meta">{c.timestamp} • {c.from_specialty} → {c.to_specialty} ({c.status})</div>
                <div style={{ fontSize: '0.84rem' }}>{c.note}</div>
              </div>
            ))}
          </div>
        </section>
      </div>
      </main>
    </div>
  )
}

