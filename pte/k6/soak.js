import { prepareSessions } from './weather.js';

export { default, teardown } from './weather.js';

const virtualUsers = 90;

export const options = {
  setupTimeout: '2m',
  scenarios: {
    soak: { executor: 'constant-vus', vus: virtualUsers, duration: '30m' },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    'http_req_failed{scenario:soak}': ['rate<0.01'],
    'http_req_duration{scenario:soak}': ['p(95)<500'],
    'checks{scenario:soak}': ['rate==1'],
  },
};

export function setup() {
  return prepareSessions(virtualUsers);
}
