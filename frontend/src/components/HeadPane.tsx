import { useEffect, useRef, useState } from 'react';
import { Skull } from 'lucide-react';
import { useStudio } from '../store/useStudio';
import { useHeadController } from '../hooks/useHeadController';
import { svgToDataUrl } from '../engines/export';
import type { HeadEuler } from '../types';
import { Button, EmptyState, Field, Toggle } from './ui';

export function HeadPane() {
  const { finalSvg, imagePreviewUrl } = useStudio();
  const { headRig, busy, error, result, ensureRig, updateRig, renderRig } = useHeadController();
  const [livePreview, setLivePreview] = useState(true);
  const autoRenderedRef = useRef(false);

  useEffect(() => {
    if (!headRig) {
      void ensureRig();
    }
  }, [headRig, ensureRig]);

  useEffect(() => {
    if (!headRig || !livePreview || autoRenderedRef.current) return;
    autoRenderedRef.current = true;
    void renderRig(headRig, { silent: true });
  }, [headRig, livePreview, renderRig]);

  const setPose = (changes: Partial<HeadEuler>) =>
    updateRig(
      (rig) => ({
        ...rig,
        pose: { ...rig.pose, eulerDeg: { ...rig.pose.eulerDeg, ...changes } },
      }),
      { live: livePreview },
    );

  const render = async () => {
    await renderRig();
  };

  if (!headRig) {
    return <EmptyState icon={<Skull size={24} />} title="Loading rig" body={error ?? 'Fetching the canonical head rig from the backend.'} />;
  }

  const { eulerDeg } = headRig.pose;
  const renderedSvg = result?.svg || finalSvg;

  return (
    <div className="h-full overflow-y-auto px-4 py-4">
      <div className="mx-auto max-w-4xl space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-h3 font-bold text-ink">Parametric head</h2>
            <p className="mt-1 text-dense text-muted">
              Deterministic Loomis-Reilly construction geometry. Demographic controls are stylisation inputs, never inferred from an image.
            </p>
          </div>
          <div className="w-40 shrink-0 rounded-sm border border-border bg-panel px-3 py-1">
            <Toggle label="Live preview" checked={livePreview} onChange={setLivePreview} />
          </div>
        </div>

        <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
          <div className="space-y-4">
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
                    onChange={(event) =>
                      updateRig(
                        (rig) => ({
                          ...rig,
                          demographicMorphs: { ...rig.demographicMorphs, ageYears: Number(event.target.value) },
                        }),
                        { live: livePreview },
                      )
                    }
                    className="w-full accent-[var(--accent)]" />
                </Field>
                <Field label="Dimorphism" hint={headRig.demographicMorphs.sexDimorphism.toFixed(1)}>
                  <input type="range" min={-1} max={1} step={0.1} value={headRig.demographicMorphs.sexDimorphism}
                    onChange={(event) =>
                      updateRig(
                        (rig) => ({
                          ...rig,
                          demographicMorphs: { ...rig.demographicMorphs, sexDimorphism: Number(event.target.value) },
                        }),
                        { live: livePreview },
                      )
                    }
                    className="w-full accent-[var(--accent)]" />
                </Field>
                <Field label="Jaw drop" hint={`${headRig.loomisScaffold.jawDropDeg.toFixed(0)}°`}>
                  <input type="range" min={0} max={30} step={1} value={headRig.loomisScaffold.jawDropDeg}
                    onChange={(event) =>
                      updateRig(
                        (rig) => ({
                          ...rig,
                          loomisScaffold: { ...rig.loomisScaffold, jawDropDeg: Number(event.target.value) },
                        }),
                        { live: livePreview },
                      )
                    }
                    className="w-full accent-[var(--accent)]" />
                </Field>
                <Field label="Exaggeration" hint={headRig.proportions.styleMultipliers.caricatureExaggerationK.toFixed(1)}>
                  <input type="range" min={0.5} max={2} step={0.1} value={headRig.proportions.styleMultipliers.caricatureExaggerationK}
                    onChange={(event) =>
                      updateRig(
                        (rig) => ({
                          ...rig,
                          proportions: {
                            ...rig.proportions,
                            styleMultipliers: { ...rig.proportions.styleMultipliers, caricatureExaggerationK: Number(event.target.value) },
                          },
                        }),
                        { live: livePreview },
                      )
                    }
                    className="w-full accent-[var(--accent)]" />
                </Field>
                <Field label="Preset">
                  <select
                    value={headRig.proportions.preset}
                    onChange={(event) =>
                      updateRig(
                        (rig) => ({
                          ...rig,
                          proportions: { ...rig.proportions, preset: event.target.value },
                        }),
                        { live: livePreview },
                      )
                    }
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
              <Button variant="primary" onClick={() => void render()} disabled={busy}>
                {busy ? 'Rendering…' : 'Render head'}
              </Button>
              <span className="text-micro text-muted">
                {livePreview ? 'Live preview updates as sliders move.' : 'Renders through the same assurance pipeline as model output.'}
              </span>
            </div>
          </div>

          <section className="flex min-h-[320px] flex-col rounded-md border border-border bg-canvas p-3" aria-label="Head live preview">
            <div className="mb-2 flex items-center justify-between text-micro text-muted">
              <span className="vs-label">Live preview</span>
              <span>{busy ? 'updating…' : renderedSvg ? 'synced' : 'idle'}</span>
            </div>
            <div className="relative flex flex-1 items-center justify-center">
              {renderedSvg ? (
                <div className="relative flex h-72 w-full items-center justify-center">
                  {imagePreviewUrl && (
                    <img src={imagePreviewUrl} alt="Reference" className="absolute inset-0 h-full w-full object-contain opacity-20" />
                  )}
                  <img src={svgToDataUrl(renderedSvg)} alt="Rendered parametric head" className="relative max-h-full max-w-full object-contain" />
                </div>
              ) : (
                <p className="text-center text-caption text-muted">Click Render head to preview the Loomis-Reilly SVG here or on the Preview / Compare canvas.</p>
              )}
            </div>
          </section>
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
