import { useEffect, useState } from 'react';
import { Skull } from 'lucide-react';
import { api } from '../api/client';
import { useStudio } from '../store/useStudio';
import type { HeadEuler, HeadRenderResult, HeadRig } from '../types';
import { Button, EmptyState, Field } from './ui';

export function HeadPane() {
  const { headRig, setHeadRig, setFinalSvg, setCertificate, notify } = useStudio();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<HeadRenderResult | null>(null);

  useEffect(() => {
    if (headRig) return;
    let cancelled = false;
    api.head
      .defaultRig()
      .then((rig) => {
        if (!cancelled) setHeadRig(rig);
      })
      .catch((cause: unknown) => {
        if (!cancelled) setError(cause instanceof Error ? cause.message : 'Could not load the canonical rig');
      });
    return () => {
      cancelled = true;
    };
  }, [headRig, setHeadRig]);

  const update = (change: (rig: HeadRig) => HeadRig) => {
    if (!headRig) return;
    setHeadRig(change(headRig));
    setResult(null);
    // The preview, layer tree, certificate and export all read the store.
    // Editing a rig must invalidate the previously published artifact.
    setFinalSvg('');
    setCertificate(null);
  };

  const setPose = (changes: Partial<HeadEuler>) =>
    update((rig) => ({
      ...rig,
      pose: { ...rig.pose, eulerDeg: { ...rig.pose.eulerDeg, ...changes } },
    }));

  const render = async () => {
    if (!headRig) return;
    setBusy(true);
    setError(null);
    try {
      const output = await api.head.render(headRig);
      setResult(output);
      setFinalSvg(output.svg);
      setCertificate(output.certificate);
      notify('success', 'Parametric head rendered and certified');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Render failed');
    } finally {
      setBusy(false);
    }
  };

  if (!headRig) {
    return <EmptyState icon={<Skull size={24} />} title="Loading rig" body={error ?? 'Fetching the canonical head rig from the backend.'} />;
  }

  const { eulerDeg } = headRig.pose;
  return (
    <div className="h-full overflow-y-auto px-4 py-4">
      <div className="mx-auto max-w-3xl space-y-4">
        <div>
          <h2 className="text-h3 font-bold text-ink">Parametric head</h2>
          <p className="mt-1 text-dense text-muted">
            Deterministic construction geometry. Demographic controls are stylisation inputs, never inferred from an image.
          </p>
        </div>

        <section className="rounded-md border border-border bg-panel p-4" aria-label="Pose controls">
          <h3 className="vs-label mb-3">Pose</h3>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Yaw" hint={`${eulerDeg.yaw.toFixed(0)}°`}>
              <input type="range" min={-90} max={90} step={1} value={eulerDeg.yaw}
                onChange={(event) => setPose({ yaw: Number(event.target.value) })}
                className="w-full accent-[var(--accent)]" />
            </Field>
            <Field label="Pitch" hint={`${eulerDeg.pitch.toFixed(0)}°`}>
              <input type="range" min={-45} max={45} step={1} value={eulerDeg.pitch}
                onChange={(event) => setPose({ pitch: Number(event.target.value) })}
                className="w-full accent-[var(--accent)]" />
            </Field>
            <Field label="Roll" hint={`${eulerDeg.roll.toFixed(0)}°`}>
              <input type="range" min={-30} max={30} step={1} value={eulerDeg.roll}
                onChange={(event) => setPose({ roll: Number(event.target.value) })}
                className="w-full accent-[var(--accent)]" />
            </Field>
          </div>
        </section>

        <section className="rounded-md border border-border bg-panel p-4" aria-label="Stylisation controls">
          <h3 className="vs-label mb-3">Stylisation</h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Age" hint={`${headRig.demographicMorphs.ageYears.toFixed(0)} years`}>
              <input type="range" min={0} max={90} step={1} value={headRig.demographicMorphs.ageYears}
                onChange={(event) => update((rig) => ({
                  ...rig,
                  demographicMorphs: { ...rig.demographicMorphs, ageYears: Number(event.target.value) },
                }))}
                className="w-full accent-[var(--accent)]" />
            </Field>
            <Field label="Dimorphism" hint={headRig.demographicMorphs.sexDimorphism.toFixed(1)}>
              <input type="range" min={-1} max={1} step={0.1} value={headRig.demographicMorphs.sexDimorphism}
                onChange={(event) => update((rig) => ({
                  ...rig,
                  demographicMorphs: { ...rig.demographicMorphs, sexDimorphism: Number(event.target.value) },
                }))}
                className="w-full accent-[var(--accent)]" />
            </Field>
            <Field label="Jaw drop" hint={`${headRig.loomisScaffold.jawDropDeg.toFixed(0)}°`}>
              <input type="range" min={0} max={30} step={1} value={headRig.loomisScaffold.jawDropDeg}
                onChange={(event) => update((rig) => ({
                  ...rig,
                  loomisScaffold: { ...rig.loomisScaffold, jawDropDeg: Number(event.target.value) },
                }))}
                className="w-full accent-[var(--accent)]" />
            </Field>
            <Field label="Exaggeration" hint={headRig.proportions.styleMultipliers.caricatureExaggerationK.toFixed(1)}>
              <input type="range" min={0.5} max={2} step={0.1} value={headRig.proportions.styleMultipliers.caricatureExaggerationK}
                onChange={(event) => update((rig) => ({
                  ...rig,
                  proportions: {
                    ...rig.proportions,
                    styleMultipliers: { ...rig.proportions.styleMultipliers, caricatureExaggerationK: Number(event.target.value) },
                  },
                }))}
                className="w-full accent-[var(--accent)]" />
            </Field>
            <Field label="Preset">
              <select
                value={headRig.proportions.preset}
                onChange={(event) => update((rig) => ({
                  ...rig,
                  proportions: { ...rig.proportions, preset: event.target.value },
                }))}
                className="h-9 w-full rounded-sm border border-control bg-surface px-2 text-dense text-ink"
              >
                <option value="realistic_canon">Realistic canon</option>
                <option value="stylized">Stylized</option>
                <option value="caricature">Caricature</option>
              </select>
            </Field>
          </div>
        </section>

        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" onClick={render} disabled={busy}>
            {busy ? 'Rendering…' : 'Render head'}
          </Button>
          <span className="text-micro text-muted">Renders through the same assurance pipeline as model output.</span>
        </div>

        {error && <p role="alert" className="rounded-sm border border-danger px-3 py-2 text-dense text-danger">{error}</p>}

        {result && (
          <section className="rounded-md border border-border bg-panel p-4" aria-label="Render certificate">
            <h3 className="vs-label mb-3">Measured certificate</h3>
            <dl className="grid gap-2 text-dense sm:grid-cols-2">
              <div><dt className="text-muted">Digest</dt><dd className="vs-mono break-all text-ink">{result.digest}</dd></div>
              <div><dt className="text-muted">Colours / nodes</dt><dd className="text-ink">{result.certificate.colors.actual} / {result.certificate.geometry.nodes}</dd></div>
              <div><dt className="text-muted">Landmarks / splines</dt><dd className="text-ink">{result.geometry.landmarkCount} / {result.geometry.splineCount}</dd></div>
              <div><dt className="text-muted">True vector</dt><dd className="text-ink">{result.certificate.vector.true_vector ? 'yes' : 'no'}</dd></div>
            </dl>
            {result.warnings.map((warning) => (
              <p key={warning} className="mt-2 text-micro text-warning">{warning}</p>
            ))}
          </section>
        )}
      </div>
    </div>
  );
}

export default HeadPane;
