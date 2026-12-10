import React, { useEffect, useRef, useState } from 'react'
import { Activity, AlertTriangle, CheckCircle2, FileText, GitMerge, Search, Users } from 'lucide-react'
import Organ3DViewer from './Organ3DViewer.jsx'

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
  const [form, setForm] = useState({
    patient_id: 'PT-8841',
    age: 62,
    systolic_bp: 148,
    cholesterol: 242,
    fasting_glucose: 118,
    max_heart_rate: 132,
    hba1c: '',
    clinical_note: '62yo male with exertional chest tightness and mild dyspnea.',
    receiving_specialty: 'Auto',
    has_ecg: true,
    has_imaging: true,
  })

  const [analysis, setAnalysis] = useState(null)
  const [consultations, setConsultations] = useState([])
  const [consultNote, setConsultNote] = useState('')
  const [xrayResult, setXrayResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const viewerRef = useRef(null)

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
    const shots = viewerRef.current?.captureReportSnapshots?.() || []
    const viewLabels = [
      '1. Front Anatomical View (Affected Parts Highlighted)',
      '2. Isometric 3/4 View (Affected Parts Highlighted)',
      '3. Isolated Affected Sub-Parts (Close-Up — Healthy Tissue Dimmed)',
    ]
    const organImgsHtml = shots.length
      ? `<div class="box"><h3>3D Affected Organ Snapshots — ${analysis.receiving_specialty} Focus</h3>
         <p style="font-size:12px;color:#526B67">Amber-gold highlights indicate flagged anatomical sub-parts for specialist review.</p>
         <div style="display:flex;gap:14px;flex-wrap:wrap">${shots.map((s, i) => `<div><div style="font-size:11px;font-weight:bold;margin-bottom:4px">${viewLabels[i] || 'View'}</div><img src="${s}" /></div>`).join('')}</div></div>`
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

    const ecgHtml = analysis.ecg_waveform?.length
      ? `<div class="box"><h3>Streamed MIT-BIH ECG Lead-I Waveform</h3>
         <svg viewBox="0 0 600 70" style="width:100%;height:70px;background:#0F172A;border-radius:6px">
           <polyline fill="none" stroke="#00BFA5" stroke-width="1.8" points="${analysis.ecg_waveform.map((v, i) => `${(i / (analysis.ecg_waveform.length - 1)) * 600},${64 - v * 56}`).join(' ')}" />
         </svg></div>`
      : ''
    const html = `<!doctype html><html><head><title>MedCollab AI Report - ${analysis.patient_id}</title>
      <style>body{font-family:Arial,sans-serif;padding:32px;color:#102A27;max-width:900px;margin:auto}
      h1{color:#007A78;border-bottom:2px solid #00BFA5;padding-bottom:8px}
      .warn{background:#FFF8E6;border-left:4px solid #F59E0B;padding:10px;margin:12px 0;font-size:13px}
      .box{border:1px solid #D5E3E0;border-radius:8px;padding:14px;margin:14px 0}
      img{max-width:420px;border-radius:8px;border:1px solid #D5E3E0}</style></head><body>
      <h1>MedCollab AI — Multi-Specialty Decision Support Report</h1>
      <div class="warn"><strong>DECISION SUPPORT ONLY:</strong> ${analysis.disclaimer}</div>
      <p><strong>Patient ID:</strong> ${analysis.patient_id} | <strong>Receiving Specialty:</strong> ${analysis.receiving_specialty}</p>
      ${organImgsHtml}
      ${ecgHtml}
      ${xrayResult ? `<div class="box"><h3>Chest X-Ray Saliency & Thoracic Flag</h3><p><strong>${xrayResult.finding_flag}</strong> (${(xrayResult.thoracic_flag_score * 100).toFixed(1)}%)</p><img src="${xrayResult.heatmap_data_url}" /></div>` : ''}
      <div class="box"><h3>1. Missing-Info & Workup Flags (${Math.round(analysis.missing_info.completeness_score * 100)}% Complete)</h3>
      <p>${analysis.missing_info.suggested_workup_flags.join('<br/>') || 'All critical fields present.'}</p></div>
      <div class="box"><h3>2. Ranked Specialty Consults & SHAP Drivers</h3>
      ${rankBarsHtml}
      <h4 style="margin-top:12px;font-size:13px;color:#007A78">SHAP Feature Attributions (Explanation Only)</h4>
      ${shapBarsHtml}</div>
      <div class="box"><h3>3. Cross-Modality Consensus</h3>
      <p><strong>Status:</strong> ${analysis.consensus?.consensus_status} (Mean JSD: ${analysis.consensus?.mean_js_divergence})<br/>
      ${analysis.consensus?.collaboration_recommendation}</p></div>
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
    fetch('/api/consultations')
      .then((r) => r.json())
      .then((d) => setConsultations(d.consultations || []))
      .catch(() => {})
    fetch('/api/plots')
      .then((r) => r.json())
      .then((d) => setPlots(d.plots || []))
      .catch(() => {})
    runAnalysis()
  }, [])

  const submitConsultation = async (e) => {
    e.preventDefault()
    if (!consultNote.trim()) return
    const res = await fetch('/api/consultations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        patient_id: form.patient_id,
        from_specialty: 'Internal Medicine',
        to_specialty: form.receiving_specialty,
        note: consultNote,
      }),
    })
    const data = await res.json()
    setConsultations(data.consultations || [])
    setConsultNote('')
  }

  return (
    <div>
      <header className="topbar">
        <div>
          <h1>MedCollab AI</h1>
          <div className="subtitle">Intelligent Multi-Specialty Clinical Collaboration & Decision Support</div>
        </div>
        <span className="badge badge-ok">4-Branch Multimodal Pipeline</span>
      </header>

      <div className="disclaimer-banner">
        DECISION SUPPORT ONLY: Outputs represent statistical flags, specialty rankings, and retrieved evidence for clinician review. They do NOT constitute a medical diagnosis.
      </div>

      {analysis && !analysis.error && (
        <div style={{ maxWidth: '1360px', margin: '1rem auto 0', padding: '0 1.5rem', display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '1rem' }}>
          <div className="card" style={{ padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600 }}>RECORD COMPLETENESS</div>
            <div style={{ fontSize: '1.35rem', fontWeight: 700, color: '#007A78' }}>{Math.round(analysis.missing_info.completeness_score * 100)}%</div>
          </div>
          <div className="card" style={{ padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600 }}>PRIMARY CONSULT</div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#0B2B26' }}>{analysis.specialty_rankings?.[0]?.suggested_specialty || '—'}</div>
          </div>
          <div className="card" style={{ padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600 }}>CONSENSUS STATUS</div>
            <div style={{ fontSize: '1.05rem', fontWeight: 700, color: analysis.consensus?.consensus_status === 'ALIGNED' ? '#065F46' : '#B45309' }}>
              {analysis.consensus?.consensus_status || '—'}
            </div>
          </div>
          <div className="card" style={{ padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600 }}>ACTIVE MODALITIES</div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#007A78' }}>
              {2 + (form.has_ecg ? 1 : 0) + (form.has_imaging ? 1 : 0)} / 4 Branches
            </div>
          </div>
        </div>
      )}

      <main className="container">
        {/* Left: Multimodal Patient Intake */}
        <section className="card">
          <h2><Activity size={18} /> Multimodal Patient Intake</h2>
          <div style={{ display: 'flex', gap: '0.4rem', marginBottom: '0.85rem', flexWrap: 'wrap' }}>
            <button type="button" onClick={() => applyPreset('cardiac')} style={{ fontSize: '0.75rem', padding: '0.3rem 0.55rem', borderRadius: '5px', border: '1px solid var(--border-subtle)', background: '#F4F8F7', cursor: 'pointer' }}>Acute Chest Pain</button>
            <button type="button" onClick={() => applyPreset('endo')} style={{ fontSize: '0.75rem', padding: '0.3rem 0.55rem', borderRadius: '5px', border: '1px solid var(--border-subtle)', background: '#F4F8F7', cursor: 'pointer' }}>Uncontrolled Diabetes</button>
            <button type="button" onClick={() => applyPreset('pulm')} style={{ fontSize: '0.75rem', padding: '0.3rem 0.55rem', borderRadius: '5px', border: '1px solid var(--border-subtle)', background: '#F4F8F7', cursor: 'pointer' }}>Respiratory Distress</button>
          </div>
          <form onSubmit={runAnalysis}>
            <div className="grid-2">
              <div className="form-group">
                <label>Patient ID</label>
                <input value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Age</label>
                <input type="number" value={form.age} onChange={(e) => setForm({ ...form, age: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Systolic BP (mmHg)</label>
                <input type="number" value={form.systolic_bp} onChange={(e) => setForm({ ...form, systolic_bp: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Cholesterol (mg/dL)</label>
                <input type="number" value={form.cholesterol} onChange={(e) => setForm({ ...form, cholesterol: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Fasting Glucose</label>
                <input type="number" value={form.fasting_glucose} onChange={(e) => setForm({ ...form, fasting_glucose: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Max Heart Rate (bpm)</label>
                <input type="number" value={form.max_heart_rate} onChange={(e) => setForm({ ...form, max_heart_rate: e.target.value })} />
              </div>
              <div className="form-group">
                <label>HbA1c (% — leave blank to test missing-info)</label>
                <input type="number" step="0.1" value={form.hba1c} onChange={(e) => setForm({ ...form, hba1c: e.target.value })} />
              </div>
            </div>

            <div className="form-group">
              <label>Receiving Specialty (for Specialty-Aware Summary)</label>
              <select value={form.receiving_specialty} onChange={(e) => setForm({ ...form, receiving_specialty: e.target.value })}>
                <option value="Auto">Auto (Model&apos;s #1 Ranked Specialist)</option>
                {SPECIALTIES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>

            <div className="form-group">
              <label>Clinical Note (Phase 2 NLP)</label>
              <textarea rows={3} value={form.clinical_note} onChange={(e) => setForm({ ...form, clinical_note: e.target.value })} />
            </div>

            <div className="grid-2" style={{ marginBottom: '0.75rem', fontSize: '0.85rem' }}>
              <label><input type="checkbox" checked={form.has_ecg} onChange={(e) => setForm({ ...form, has_ecg: e.target.checked })} /> Include 12-Lead ECG (Phase 3)</label>
              <label><input type="checkbox" checked={form.has_imaging} onChange={(e) => setForm({ ...form, has_imaging: e.target.checked })} /> Include Chest X-Ray (Phase 4)</label>
            </div>

            {form.has_imaging && (
              <div className="form-group">
                <label>Upload Chest X-Ray (Phase 4 Saliency)</label>
                <input type="file" accept="image/*" onChange={handleXrayUpload} />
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
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
              <h2 style={{ marginBottom: 0 }}><AlertTriangle size={18} /> Missing-Info Detector (Phase 1)</h2>
              {analysis && !analysis.error && (
                <button type="button" onClick={downloadReport} style={{ fontSize: '0.75rem', padding: '0.3rem 0.6rem', background: '#0B2B26', color: '#fff', border: 'none', borderRadius: '5px', cursor: 'pointer' }}>
                  Export Report
                </button>
              )}
            </div>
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
            <h2><CheckCircle2 size={18} /> Specialty Ranker & SHAP Explainability</h2>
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

          <Organ3DViewer
            ref={viewerRef}
            affectedSpecialty={analysis?.specialty_rankings?.[0]?.suggested_specialty}
            shapExplanation={analysis?.shap_explanation || []}
          />

          {form.has_ecg && analysis?.ecg_waveform?.length > 0 && (
            <div className="card full-span">
              <h2>Streamed MIT-BIH ECG Lead-I Waveform (Phase 3)</h2>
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
            <h2><GitMerge size={18} /> Explainable Consensus Engine (Phase 5)</h2>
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
            <h2><FileText size={18} /> Specialty-Aware Summary & PubMed Evidence</h2>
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
                    <a href={`https://pubmed.ncbi.nlm.nih.gov/${art.pmid}/`} target="_blank" rel="noreferrer" style={{ color: '#007A78', fontWeight: 600 }}>
                      PMID {art.pmid}
                    </a>: {art.title}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Similar Cases & Timeline */}
          <div className="card">
            <h2><Search size={18} /> Similar Cases (FAISS) & <Users size={18} /> Collaboration Timeline</h2>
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
      </main>
    </div>
  )
}

