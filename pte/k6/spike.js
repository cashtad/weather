import exec from 'k6/execution';
import weatherIteration, { prepareSessions } from './weather.js';

export { teardown } from './weather.js';

const steadyUsers = 90;
const peakUsers = 500;
const steadySeconds = 60;
const transitionSeconds = 1;
const peakSeconds = 30;
const recoveryStartsAt = steadySeconds + peakSeconds + 2 * transitionSeconds;

export const options = {
  setupTimeout: '6m',
  scenarios: {
    spike: {
      executor: 'ramping-vus',
      startVUs: steadyUsers,
      stages: [
        { target: steadyUsers, duration: `${steadySeconds}s` },
        { target: peakUsers, duration: `${transitionSeconds}s` },
        { target: peakUsers, duration: `${peakSeconds}s` },
        { target: steadyUsers, duration: `${transitionSeconds}s` },
        { target: steadyUsers, duration: `${steadySeconds}s` },
      ],
    },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    'checks{scenario:spike}': ['rate==1'],
    'http_req_failed{scenario:spike,phase:before}': ['rate<0.01'],
    'http_req_failed{scenario:spike,phase:peak}': ['rate<0.01'],
    'http_req_failed{scenario:spike,phase:recovery}': ['rate<0.01'],
    'http_req_duration{scenario:spike,phase:before}': ['p(95)<500'],
    'http_req_duration{scenario:spike,phase:peak}': ['p(95)<5000'],
    'http_req_duration{scenario:spike,phase:recovery}': ['p(95)<500'],
  },
};

export function setup() {
  return prepareSessions(peakUsers);
}

export default function (sessions) {
  const elapsedSeconds = (Date.now() - exec.scenario.startTime) / 1000;
  let phase = 'before';
  if (elapsedSeconds >= recoveryStartsAt) {
    phase = 'recovery';
  } else if (elapsedSeconds >= steadySeconds) {
    phase = 'peak';
  }
  exec.vu.tags.phase = phase;
  weatherIteration(sessions);
}
