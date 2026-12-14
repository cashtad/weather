import exec from 'k6/execution';
import weatherIteration, { prepareSessions } from './weather.js';

export { teardown } from './weather.js';

const api = __ENV.PTE_API_URL || 'http://frontend/api/v1';
if (!/^http:\/\/(?:frontend|localhost|127\.0\.0\.1)(?::\d+)?\/api\/v1$/.test(api)) {
  throw new Error('Use the local PTE stack for this test.');
}

const errorLimit = 'rate<0.01';
const latencyLimit = 'p(95)<5000';
const stopOnErrors = { threshold: errorLimit, abortOnFail: true, delayAbortEval: '20s' };
const stopOnLatency = { threshold: latencyLimit, abortOnFail: true, delayAbortEval: '20s' };
const profiles = {
  standard: { levels: [60, 120, 240, 360], setupTimeout: '4m', latencyThreshold: 'p(95)<500' },
  high: { levels: [300, 500, 750, 1000], setupTimeout: '10m', latencyThreshold: stopOnLatency },
  capacity: {
    levels: [60, 90, 120, 150, 180, 210, 240],
    setupTimeout: '4m',
    latencyThreshold: stopOnLatency,
    rampDuration: '10s',
  },
  overload: {
    levels: [180, 240, 500, 1000, 1750, 2000],
    setupTimeout: '20m',
    teardownTimeout: '5m',
    latencyThreshold: latencyLimit,
    errorThreshold: errorLimit,
  },
};
const profileName = __ENV.PTE_STRESS_PROFILE;
const profile = Object.hasOwn(profiles, profileName) ? profiles[profileName] : profiles.standard;
const {
  levels, setupTimeout, latencyThreshold, errorThreshold = stopOnErrors,
  rampDuration = '15s', teardownTimeout = '2m',
} = profile;
const peakUsers = levels[levels.length - 1];
const steadyThresholds = Object.fromEntries(levels.flatMap((users) => [
  [`http_req_duration{scenario:stress,plateau:${users}}`, [latencyThreshold]],
  [`http_req_failed{scenario:stress,plateau:${users}}`, [errorThreshold]],
]));

export const options = {
  setupTimeout,
  teardownTimeout,
  scenarios: {
    stress: {
      executor: 'ramping-vus',
      startVUs: levels[0],
      stages: [
        { target: levels[0], duration: '45s' },
        ...levels.slice(1).flatMap((target) => [
          { target, duration: rampDuration },
          { target, duration: '45s' },
        ]),
        { target: 0, duration: rampDuration },
      ],
    },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    ...steadyThresholds,
    'http_req_failed{scenario:stress}': [errorThreshold],
    'checks{scenario:stress}': ['rate==1'],
  },
};

export function setup() {
  return prepareSessions(peakUsers);
}

export default function (sessions) {
  const activeUsers = exec.instance.vusActive;
  exec.vu.tags.plateau = levels.includes(activeUsers) ? String(activeUsers) : 'ramp';
  weatherIteration(sessions);
}
