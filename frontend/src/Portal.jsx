import React, { useState } from 'react'
import {
  Activity, ArrowRight, BookOpen, Brain, ChevronRight, CircleDot, Cross, Eye, EyeOff,
  HeartPulse, LayoutGrid, LockKeyhole, LogOut, Mail, Orbit, ScanLine, Stethoscope, Waves,
} from 'lucide-react'
import cardiacAtlas from './assets/cardiac-atlas.webp'

export function PortalHeader({ user, onLogout }) {
  return <header className="portal-header">
    <div className="header-inner">
      <div className="wordmark"><span className="brand-mark"><Cross size={23} strokeWidth={2.6} /></span>MedCollab<span className="brand-ai">AI</span></div>
      {user ? <div className="user-tools"><span>{user.name}</span><button type="button" className="quiet-button" onClick={onLogout}><LogOut size={15} /> Sign out</button></div>
        : <span className="portal-label"><LayoutGrid size={15} /> Clinical portal</span>}
    </div>
  </header>
}

function Atlas() {
  return <figure className="atlas">
    <div className="atlas-header"><span><BookOpen size={16} /> Anatomy atlas</span><span className="figure-id">FIG. 01</span></div>
    <div className="specimen">
      <div className="atlas-ring ring-outer" /><div className="atlas-ring ring-inner" />
      <div className="atlas-axis axis-x" /><div className="atlas-axis axis-y" />
      <div className="specimen-plate"><img src={cardiacAtlas} alt="Lavender anatomical illustration of the human heart seen from the front" />
      <div className="annotation annotation-arch"><span>Aortic arch</span><i /></div>
      <div className="annotation annotation-apex"><i /><span>Apex</span></div></div>
    </div>
    <figcaption><div className="atlas-kicker"><span /> Cardiovascular system</div><h2>The human heart<span>.</span></h2><div className="atlas-foot"><span><ScanLine size={14} /> Anterior view</span><HeartPulse size={23} /></div></figcaption>
  </figure>
}

const demoRoles = [
  ['Diagnostic', 'diagnostic', 'diag123', Stethoscope],
  ['Cardiology', 'cardiology', 'spec123', HeartPulse],
  ['Pulmonology', 'pulmonology', 'spec123', Waves],
  ['Endocrinology', 'endocrinology', 'spec123', Orbit],
  ['Neurology', 'neurology', 'spec123', Brain],
]

export function AccessPortal({ specialties, onLogin, onSignup, patientId, onPatientId, phone, onPhone }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('diagnostic@medcollab.ai')
  const [password, setPassword] = useState('diag123')
  const [showPassword, setShowPassword] = useState(false)
  const [name, setName] = useState('')
  const [role, setRole] = useState('specialist')
  const [specialty, setSpecialty] = useState('Cardiology')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const login = mode === 'login'

  function switchMode(next) {
    if (next === mode) return
    setMode(next)
    setEmail(next === 'login' ? 'diagnostic@medcollab.ai' : '')
    setPassword(next === 'login' ? 'diag123' : '')
    setShowPassword(false)
    setError('')
  }

  async function authenticate(action) {
    setPending(true)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(err.message)
    } finally {
      setPending(false)
    }
  }

  function submit(e) {
    e.preventDefault()
    authenticate(() => login ? onLogin({ email, password }) : onSignup({ email, password, name, role, specialty }))
  }

  return <div className="portal">
    <PortalHeader />
    <main className="access-layout">
      <Atlas />
      <section className="access-panel">
        <div className="access-content">
          <div className="section-kicker"><span /> Workspace access</div>
          <h1>{login ? 'Welcome back' : 'Create an account'}<em>.</em></h1>
          <p className="intro">{login ? 'Sign in to your clinical collaboration workspace.' : 'Choose your role to set up your workspace.'}</p>
          <div className="mode-switch" aria-label="Account access">
            <button type="button" disabled={pending} aria-pressed={login} onClick={() => switchMode('login')}>Sign in</button>
            <button type="button" disabled={pending} aria-pressed={!login} onClick={() => switchMode('signup')}>Create account</button>
          </div>
          <form className="access-form" onSubmit={submit}>
            {!login && <>
              <label>Full name<input autoComplete="name" required value={name} onChange={e => setName(e.target.value)} /></label>
              <div className="field-pair">
                <div><label htmlFor="signup-role">Role</label><select id="signup-role" value={role} onChange={e => setRole(e.target.value)}><option value="diagnostic">Diagnostic doctor</option><option value="specialist">Specialist</option><option value="patient">Patient</option></select></div>
                {role === 'specialist' && <div><label htmlFor="signup-specialty">Specialty</label><select id="signup-specialty" value={specialty} onChange={e => setSpecialty(e.target.value)}>{specialties.map(s => <option key={s}>{s}</option>)}</select></div>}
              </div>
              {role === 'patient' && <div className="field-pair"><label>Patient ID<input value={patientId} onChange={e => onPatientId(e.target.value)} /></label><label>Mobile number<input type="tel" value={phone} onChange={e => onPhone(e.target.value)} /></label></div>}
            </>}
            <label htmlFor="access-email">Email address</label>
            <div className="input-icon"><Mail size={17} /><input required id="access-email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} /></div>
            <label htmlFor="access-password">Password</label>
            <div className="input-icon"><LockKeyhole size={17} /><input required id="access-password" type={showPassword ? 'text' : 'password'} autoComplete={login ? 'current-password' : 'new-password'} value={password} onChange={e => setPassword(e.target.value)} /><button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
            {error && <p role="alert" className="error-message">{error}</p>}
            <button type="submit" className="access-submit" disabled={pending}>{pending ? 'Connecting…' : login ? 'Sign in to workspace' : 'Create account'}<ArrowRight size={17} /></button>
          </form>
          {login && <section className="demo-section" aria-label="Demo workspaces">
            <div className="demo-title"><span />Quick demo access<span /></div>
            <div className="demo-roles">{demoRoles.map(([label, id, pass, Icon]) => <button key={id} disabled={pending} onClick={() => authenticate(() => onLogin({ email: id + '@medcollab.ai', password: pass }))}><Icon size={15} />{label}</button>)}</div>
          </section>}
        </div>
      </section>
    </main>
    <footer className="portal-footer"><span><Activity size={14} /> Clinical decision support</span><span>MedCollab AI</span></footer>
  </div>
}

export function WorkspaceTitle({ section, title, children }) {
  return <div className="workspace-title"><div className="crumb"><CircleDot size={14} /> Clinical portal <ChevronRight size={12} /> {section}</div><h1>{title}</h1>{children && <p>{children}</p>}</div>
}
