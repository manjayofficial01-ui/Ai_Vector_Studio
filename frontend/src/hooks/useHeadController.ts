import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import { useStudio } from '../store/useStudio';
import type { HeadEuler, HeadRenderResult, HeadRig } from '../types';

interface RenderOptions {
  silent?: boolean;
}

interface UpdateOptions {
  live?: boolean;
}

export function useHeadController() {
  const { headRig, setHeadRig, setFinalSvg, setCertificate, notify } = useStudio();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<HeadRenderResult | null>(null);

  const mountedRef = useRef(true);
  const inFlightRef = useRef(false);
  const pendingRef = useRef<{ rig: HeadRig; silent: boolean } | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const ensureRig = useCallback(async (): Promise<HeadRig | null> => {
    const current = useStudio.getState().headRig;
    if (current) return current;
    try {
      const rig = await api.head.defaultRig();
      setHeadRig(rig);
      return rig;
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'Could not load the canonical rig';
      if (mountedRef.current) setError(message);
      notify('error', message);
      return null;
    }
  }, [setHeadRig, notify]);

  const executeLoop = useCallback(
    async (initialRig: HeadRig, initialSilent: boolean): Promise<HeadRenderResult | null> => {
      inFlightRef.current = true;
      if (mountedRef.current) {
        setBusy(true);
        setError(null);
      }
      let lastOutput: HeadRenderResult | null = null;
      let nextItem: { rig: HeadRig; silent: boolean } | null = { rig: initialRig, silent: initialSilent };

      try {
        while (nextItem) {
          const { rig, silent } = nextItem;
          pendingRef.current = null;
          try {
            const output = await api.head.render(rig);
            lastOutput = output;
            if (mountedRef.current) setResult(output);
            setFinalSvg(output.svg);
            setCertificate(output.certificate);
            if (!silent) {
              notify('success', 'Parametric head rendered and certified');
            }
          } catch (cause) {
            const message = cause instanceof Error ? cause.message : 'Render failed';
            if (mountedRef.current) setError(message);
            if (!silent) {
              notify('error', message);
            }
          }
          nextItem = pendingRef.current;
        }
      } finally {
        inFlightRef.current = false;
        if (mountedRef.current) setBusy(false);
      }
      return lastOutput;
    },
    [setFinalSvg, setCertificate, notify],
  );

  const renderRig = useCallback(
    async (explicitRig?: HeadRig, options?: RenderOptions): Promise<HeadRenderResult | null> => {
      const silent = options?.silent ?? false;
      const target = explicitRig ?? (await ensureRig());
      if (!target) return null;

      if (inFlightRef.current) {
        // Coalesce rapid slider moves: keep only the newest pending rig and
        // preserve non-silent notification if explicitly requested.
        const prevSilent = pendingRef.current ? pendingRef.current.silent : true;
        pendingRef.current = { rig: target, silent: prevSilent && silent };
        return null;
      }

      return executeLoop(target, silent);
    },
    [ensureRig, executeLoop],
  );

  const updateRig = useCallback(
    (change: (rig: HeadRig) => HeadRig, options?: UpdateOptions) => {
      const current = useStudio.getState().headRig;
      if (!current) return;
      const next = change(current);
      setHeadRig(next);
      if (options?.live) {
        void renderRig(next, { silent: true });
      } else {
        setResult(null);
        setFinalSvg('');
        setCertificate(null);
      }
    },
    [setHeadRig, renderRig, setFinalSvg, setCertificate],
  );

  const setPose = useCallback(
    (changes: Partial<HeadEuler>, autoRender = false) => {
      updateRig(
        (rig) => ({
          ...rig,
          pose: { ...rig.pose, eulerDeg: { ...rig.pose.eulerDeg, ...changes } },
        }),
        { live: autoRender },
      );
    },
    [updateRig],
  );

  return {
    headRig,
    busy,
    error,
    setError,
    result,
    ensureRig,
    updateRig,
    setPose,
    renderRig,
  };
}
