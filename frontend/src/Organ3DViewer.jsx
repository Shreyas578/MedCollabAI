import React, { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import * as THREE from 'three'
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

const ORGAN_COLORS = {
  heart: '#B91C1C',
  lungs: '#E5989B',
  brain: '#E8C5B0',
  liver: '#7F2722',
  kidneys: '#8B3A3A',
  pancreas: '#E6B86A',
  stomach: '#D89A8C',
  intestine: '#D89A8C',
  thyroid: '#C97A7E',
  spleen: '#6B2D5C',
  bladder: '#D48C84',
  eye: '#F1F5F9',
  spine: '#EAE4D7',
  skull: '#EAE4D7',
  ribs: '#EAE4D7',
  pelvis: '#EAE4D7',
  femur: '#EAE4D7',
  diaphragm: '#B85C5C',
  uterus: '#C96A6E',
  prostate: '#C97A7E',
  larynx: '#D99B9B',
  ear: '#E2B49A',
}

const ORGAN_OPTIONS = [
  { key: 'heart', label: 'Heart (Cardiology)' },
  { key: 'lungs', label: 'Lungs (Pulmonology)' },
  { key: 'brain', label: 'Brain (Neurology)' },
  { key: 'liver', label: 'Liver (Hepatology)' },
  { key: 'kidneys', label: 'Kidneys (Nephrology)' },
  { key: 'pancreas', label: 'Pancreas (Endocrinology)' },
  { key: 'stomach', label: 'Stomach (Gastroenterology)' },
  { key: 'intestine', label: 'Intestines (Colorectal / GI)' },
  { key: 'thyroid', label: 'Thyroid (Endocrinology)' },
  { key: 'spleen', label: 'Spleen (Hematology)' },
  { key: 'bladder', label: 'Bladder (Urology)' },
  { key: 'eye', label: 'Eye (Ophthalmology)' },
  { key: 'spine', label: 'Spine (Orthopedics)' },
  { key: 'skull', label: 'Skull (Craniofacial)' },
  { key: 'ribs', label: 'Ribcage (Thoracic)' },
  { key: 'pelvis', label: 'Pelvis (Orthopedics)' },
  { key: 'femur', label: 'Femur (Orthopedics)' },
  { key: 'diaphragm', label: 'Diaphragm (Pulmonology)' },
  { key: 'uterus', label: 'Uterus (OB/GYN)' },
  { key: 'prostate', label: 'Prostate (Urology)' },
  { key: 'larynx', label: 'Larynx (ENT)' },
  { key: 'ear', label: 'Ear (ENT / Audiology)' },
]

const Organ3DViewer = forwardRef(function Organ3DViewer({ affectedSpecialty, shapExplanation = [] }, ref) {
  const mountRef = useRef(null)
  const cameraRef = useRef(null)
  const controlsRef = useRef(null)
  const groupRef = useRef(null)
  const rendererRef = useRef(null)
  const sceneRef = useRef(null)
  const [organKey, setOrganKey] = useState('heart')
  const [theme, setTheme] = useState('anatomical')
  const [opacity, setOpacity] = useState(1.0)
  const [partsCount, setPartsCount] = useState(0)
  const [viewerMessage, setViewerMessage] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedPart, setSelectedPart] = useState(null)
  const [hoveredPart, setHoveredPart] = useState(null)
  const [isolateSelected, setIsolateSelected] = useState(false)

  // Auto-select organ matching top-ranked specialty
  useEffect(() => {
    const map = {
      Cardiology: 'heart',
      Pulmonology: 'lungs',
      Radiology: 'lungs',
      Neurology: 'brain',
      Endocrinology: 'pancreas',
    }
    if (affectedSpecialty && map[affectedSpecialty]) {
      setOrganKey(map[affectedSpecialty])
    }
  }, [affectedSpecialty])

  useEffect(() => {
    const container = mountRef.current
    if (!container) return

    const width = container.clientWidth || 600
    const height = 380

    const scene = new THREE.Scene()
    scene.background = new THREE.Color('#0F172A')
    sceneRef.current = scene

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 2000)
    camera.position.set(110, 75, 130)
    cameraRef.current = camera

    setViewerMessage('')
    setPartsCount(0)
    let renderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    } catch {
      setLoading(false)
      setViewerMessage('3D viewing requires WebGL in this browser.')
      return
    }
    renderer.setSize(width, height)
    rendererRef.current = renderer
    container.innerHTML = ''
    container.appendChild(renderer.domElement)
    const observer = new ResizeObserver(() => {
      const width = container.clientWidth
      if (!width) return
      renderer.setSize(width, height)
      camera.aspect = width / height
      camera.updateProjectionMatrix()
    })
    observer.observe(container)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controlsRef.current = controls

    scene.add(new THREE.AmbientLight(0xffffff, 0.55))
    const keyLight = new THREE.DirectionalLight(0xfff5eb, 1.1)
    keyLight.position.set(100, 150, 120)
    scene.add(keyLight)
    const rimLight = new THREE.DirectionalLight(0x93c5fd, 0.45)
    rimLight.position.set(-120, -80, -100)
    scene.add(rimLight)

    const group = new THREE.Group()
    groupRef.current = group
    scene.add(group)

    const raycaster = new THREE.Raycaster()
    const mouse = new THREE.Vector2()

    let cancelled = false
    setLoading(true)
    setSelectedPart(null)

    fetch(`/api/organs/${organKey}?limit=250`)
      .then((r) => r.json())
      .then(async (data) => {
        if (cancelled) return
        const parts = data.parts || []
        setPartsCount(parts.length)
        const loader = new OBJLoader()

        await Promise.all(
          parts.map(async (p) => {
            if (cancelled) return
            try {
              const obj = await loader.loadAsync(p.url)
              if (cancelled) return
              const lower = p.name.toLowerCase()
              const isFlagged =
                lower.includes('artery') ||
                lower.includes('ventricle') ||
                lower.includes('bronch') ||
                lower.includes('lobe')
              const isBone =
                lower.includes('bone') ||
                lower.includes('rib') ||
                lower.includes('vertebra') ||
                lower.includes('skull') ||
                lower.includes('pelvis') ||
                lower.includes('femur') ||
                lower.includes('sternum')

              const isArtery = lower.includes('artery') || lower.includes('aorta')
              const isVein = lower.includes('vein') || lower.includes('vena cava')
              const isNerve = lower.includes('nerve') || lower.includes('optic') || lower.includes('ganglion')
              const isCartilage = lower.includes('trachea') || lower.includes('bronch') || lower.includes('cartilage')

              const subPartColor = isBone
                ? '#EAE4D7'
                : isArtery
                ? '#DC2626'
                : isVein
                ? '#2563EB'
                : isNerve
                ? '#FACC15'
                : isCartilage
                ? '#CBD5E1'
                : (ORGAN_COLORS[organKey] || '#C97A7E')

              const baseColor =
                theme === 'hologram'
                  ? '#38BDF8'
                  : theme === 'teal'
                  ? '#14B8A6'
                  : subPartColor

              obj.traverse((child) => {
                if (child.isMesh) {
                  child.userData = { partName: p.name, isFlagged }
                  child.material = new THREE.MeshStandardMaterial({
                    color: baseColor,
                    emissive: '#000000',
                    emissiveIntensity: 0,
                    roughness: isBone ? 0.6 : 0.38,
                    metalness: 0.05,
                    transparent: opacity < 1.0,
                    opacity,
                  })
                }
              })
              group.add(obj)
            } catch {
              // Skip malformed mesh
            }
          })
        )

        if (cancelled) return
        if (!group.children.length) setViewerMessage('No anatomical model is available for this organ.')
        // Center and scale the loaded organ group
        const box = new THREE.Box3().setFromObject(group)
        if (!box.isEmpty()) {
          const center = box.getCenter(new THREE.Vector3())
          const size = box.getSize(new THREE.Vector3())
          const maxDim = Math.max(size.x, size.y, size.z) || 1
          const scale = 110 / maxDim
          group.scale.setScalar(scale)
          group.position.sub(center.multiplyScalar(scale))
        }
        setLoading(false)
      })
      .catch(() => {
        if (!cancelled) {
          setViewerMessage('The anatomical model could not be loaded.')
          setLoading(false)
        }
      })

    const onClick = (e) => {
      const rect = renderer.domElement.getBoundingClientRect()
      mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1
      mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1
      raycaster.setFromCamera(mouse, camera)
      const hits = raycaster.intersectObjects(group.children, true)
      if (hits.length > 0) {
        const { partName, isFlagged } = hits[0].object.userData
        setSelectedPart({ partName, isFlagged })
      }
    }
    renderer.domElement.addEventListener('click', onClick)

    const onMouseMove = (e) => {
      const rect = renderer.domElement.getBoundingClientRect()
      mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1
      mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1
      raycaster.setFromCamera(mouse, camera)
      const hits = raycaster.intersectObjects(group.children, true)
      if (hits.length > 0) {
        const { partName, isFlagged } = hits[0].object.userData
        setHoveredPart({ partName, isFlagged, x: e.clientX - rect.left, y: e.clientY - rect.top })
        renderer.domElement.style.cursor = 'pointer'
      } else {
        setHoveredPart(null)
        renderer.domElement.style.cursor = 'grab'
      }
    }
    renderer.domElement.addEventListener('mousemove', onMouseMove)

    let animId
    const animate = () => {
      animId = requestAnimationFrame(animate)
      controls.update()
      renderer.render(scene, camera)
    }
    animate()

    return () => {
      cancelled = true
      cancelAnimationFrame(animId)
      renderer.domElement.removeEventListener('click', onClick)
      renderer.domElement.removeEventListener('mousemove', onMouseMove)
      observer.disconnect()
      controls.dispose()
      renderer.dispose()
      renderer.domElement.remove()
      rendererRef.current = null
    }
  }, [organKey, theme])

  // Live-update opacity & isolated-part showcase without reloading meshes
  useEffect(() => {
    if (!groupRef.current) return
    groupRef.current.traverse((child) => {
      if (child.isMesh && child.material) {
        const isSelected = selectedPart && child.userData.partName === selectedPart.partName
        const targetOpacity = isolateSelected && selectedPart ? (isSelected ? 1.0 : 0.1) : opacity
        child.material.transparent = targetOpacity < 1.0
        child.material.opacity = targetOpacity
        child.material.needsUpdate = true
      }
    })
  }, [opacity, isolateSelected, selectedPart])

  useImperativeHandle(ref, () => ({
    captureReportSnapshots: () => {
      const ren = rendererRef.current
      const scn = sceneRef.current
      const cam = cameraRef.current
      const grp = groupRef.current
      if (!ren || !scn || !cam || !grp?.children.length) return { shots: [], flaggedParts: [] }

      const prevPos = cam.position.clone()
      const saved = []
      const flaggedSet = new Set()
      grp.traverse((c) => {
        if (c.isMesh && c.material) {
          saved.push({ mat: c.material, color: c.material.color.clone(), emissive: c.material.emissive.clone(), ei: c.material.emissiveIntensity })
          if (c.userData.isFlagged) {
            flaggedSet.add(c.userData.partName)
            c.material.color.set('#F59E0B')
            c.material.emissive.set('#D97706')
            c.material.emissiveIntensity = 0.75
          }
        }
      })

      const shots = []
      for (const [x, y, z] of [[0, 0, 175], [110, 75, 130]]) {
        cam.position.set(x, y, z)
        cam.lookAt(0, 0, 0)
        ren.render(scn, cam)
        shots.push(ren.domElement.toDataURL('image/png'))
      }

      // 3rd shot: Isolated Affected Sub-Parts (hide healthy tissue)
      grp.traverse((c) => {
        if (c.isMesh && !c.userData.isFlagged) {
          c.visible = false
        }
      })
      cam.position.set(85, 55, 105)
      cam.lookAt(0, 0, 0)
      ren.render(scn, cam)
      shots.push(ren.domElement.toDataURL('image/png'))

      grp.traverse((c) => {
        if (c.isMesh) c.visible = true
      })

      saved.forEach((s) => {
        s.mat.color.copy(s.color)
        s.mat.emissive.copy(s.emissive)
        s.mat.emissiveIntensity = s.ei
        s.mat.opacity = opacity
        s.mat.transparent = opacity < 1.0
      })
      cam.position.copy(prevPos)
      ren.render(scn, cam)
      return { shots, flaggedParts: Array.from(flaggedSet) }
    },
  }))

  const setCameraView = (view) => {
    const cam = cameraRef.current
    const ctrl = controlsRef.current
    if (!cam || !ctrl) return
    if (view === 'front') cam.position.set(0, 0, 180)
    if (view === 'top') cam.position.set(0, 180, 0.1)
    if (view === 'side') cam.position.set(180, 0, 0)
    if (view === 'iso') cam.position.set(120, 90, 140)
    ctrl.target.set(0, 0, 0)
    ctrl.update()
  }

  return (
    <div className="card full-span">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap', gap: '0.5rem' }}>
        <h2 style={{ marginBottom: 0 }}>
          Anatomy viewer <span className="count">{partsCount} meshes</span>
        </h2>
        <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
          {['front', 'top', 'side', 'iso'].map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => setCameraView(v)}
              style={{ padding: '0.3rem 0.55rem', borderRadius: '5px', border: '1px solid var(--border-subtle)', background: '#F4F8F7', cursor: 'pointer', fontSize: '0.78rem', textTransform: 'capitalize' }}
            >
              {v}
            </button>
          ))}
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
            Opacity
            <input type="range" min="0.15" max="1" step="0.05" value={opacity} onChange={(e) => setOpacity(Number(e.target.value))} style={{ width: '75px' }} />
          </label>
          <select
            aria-label="Model theme"
            value={theme}
            onChange={(e) => setTheme(e.target.value)}
            style={{ padding: '0.35rem 0.6rem', borderRadius: '6px', border: '1px solid var(--border-subtle)', fontSize: '0.85rem' }}
          >
            <option value="anatomical">Theme: Anatomical</option>
            <option value="hologram">Theme: Medical Hologram</option>
            <option value="teal">Theme: Clinical Teal</option>
          </select>
          <select
            aria-label="Organ"
            value={organKey}
            onChange={(e) => setOrganKey(e.target.value)}
            style={{ padding: '0.35rem 0.6rem', borderRadius: '6px', border: '1px solid var(--border-subtle)', fontSize: '0.85rem' }}
          >
            {ORGAN_OPTIONS.map((o) => (
              <option key={o.key} value={o.key}>{o.label}</option>
            ))}
          </select>
        </div>
      </div>

      <div className={selectedPart ? 'organ-layout has-selection' : 'organ-layout'}>
        <div style={{ position: 'relative' }}>
          <div ref={mountRef} style={{ width: '100%', height: '380px', background: '#0F172A', borderRadius: '8px', overflow: 'hidden' }} />
          {viewerMessage && <div role="status" className="viewer-message">{viewerMessage}</div>}
          {hoveredPart && (
            <div style={{
              position: 'absolute',
              left: Math.min(hoveredPart.x + 12, 420),
              top: Math.max(hoveredPart.y - 28, 8),
              background: 'rgba(15, 23, 42, 0.92)',
              color: '#F8FAFC',
              padding: '0.3rem 0.6rem',
              borderRadius: '6px',
              fontSize: '0.78rem',
              pointerEvents: 'none',
              border: hoveredPart.isFlagged ? '1px solid #EF4444' : '1px solid #38BDF8',
              whiteSpace: 'nowrap',
            }}>
              {hoveredPart.partName} {hoveredPart.isFlagged ? '• Flagged' : ''}
            </div>
          )}
          {loading && (
            <div style={{ position: 'absolute', top: '12px', left: '12px', background: 'rgba(0,0,0,0.65)', color: '#fff', padding: '0.35rem 0.7rem', borderRadius: '6px', fontSize: '0.8rem' }}>
              Loading 3D anatomical meshes...
            </div>
          )}
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.4rem' }}>
            Drag to rotate 360° • Scroll to zoom • Click any organ sub-part (red = flagged, teal = baseline) to inspect SHAP & clinical impact.
          </div>
        </div>

        {selectedPart && (
          <div style={{ background: '#F4F8F7', border: '1px solid var(--border-subtle)', borderRadius: '8px', padding: '0.9rem' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>
              Selected Organ Sub-Part
            </div>
            <div style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--bg-dark)', margin: '0.25rem 0 0.5rem' }}>
              {selectedPart.partName}
            </div>
            <span className={`badge ${selectedPart.isFlagged ? 'badge-warn' : 'badge-ok'}`}>
              {selectedPart.isFlagged ? 'Flagged for Specialist Review' : 'Baseline / No Direct Flag'}
            </span>
            <div style={{ marginTop: '0.6rem' }}>
              <button
                type="button"
                onClick={() => setIsolateSelected((v) => !v)}
                style={{ width: '100%', padding: '0.35rem 0.6rem', borderRadius: '6px', border: 'none', background: isolateSelected ? '#0F172A' : '#007A78', color: '#fff', fontSize: '0.78rem', fontWeight: 600, cursor: 'pointer' }}
              >
                {isolateSelected ? 'Show Full Organ' : 'Isolate & Showcase Part'}
              </button>
            </div>
            <div style={{ marginTop: '0.75rem', fontSize: '0.8rem', fontWeight: 600, color: 'var(--teal-primary)' }}>
              SHAP Drivers for {organKey.toUpperCase()}
            </div>
            {shapExplanation.slice(0, 4).map((s) => (
              <div key={s.feature} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', padding: '0.2rem 0', borderBottom: '1px solid #E2ECEA' }}>
                <span>{s.feature}</span>
                <span style={{ fontWeight: 600, color: s.shap_contribution >= 0 ? '#065F46' : '#92400E' }}>
                  {s.shap_contribution >= 0 ? '+' : ''}{s.shap_contribution}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
})

export default Organ3DViewer

