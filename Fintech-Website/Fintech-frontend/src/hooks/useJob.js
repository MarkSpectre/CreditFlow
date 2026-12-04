import { useEffect, useRef, useState } from 'react';
import api from '../lib/api';

// Polls GET /api/jobs/{id}/ with linear backoff from 2s up to 10s.
export default function useJob(jobId) {
  const [state, setState] = useState({
    jobId, pending: Boolean(jobId), success: false, error: '', result: null,
  });
  const delay = useRef(2000);

  useEffect(() => {
    if (!jobId) return undefined;
    let cancelled = false;
    let timer;
    delay.current = 2000;

    const poll = async () => {
      try {
        const { data } = await api.get(`/api/jobs/${jobId}/`);
        if (cancelled) return;
        if (data.status === 'SUCCESS') {
          setState({ jobId, pending: false, success: true, error: '', result: data.result });
          return;
        }
        if (data.status === 'FAILED') {
          setState({ jobId, pending: false, success: false, error: data.error || 'The job failed.', result: null });
          return;
        }
      } catch (err) {
        if (!cancelled) {
          setState({
            jobId, pending: false, success: false,
            error: err.response?.data?.error || 'Could not check the job status.',
            result: null,
          });
          return;
        }
      }
      timer = setTimeout(poll, delay.current);
      delay.current = Math.min(10000, delay.current + 2000);
    };

    poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [jobId]);

  return state;
}
