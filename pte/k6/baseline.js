import { prepareSessions } from './weather.js';

export { default, teardown } from './weather.js';

const virtualUsers = 20;

export const options = {
  scenarios: {
    baseline: { executor: 'constant-vus', vus: virtualUsers, duration: '1m' },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    'http_req_failed{scenario:baseline}': ['rate<0.01'],
    'http_req_duration{scenario:baseline}': ['p(95)<500'],
    'checks{scenario:baseline}': ['rate==1'],
  },
};

export function setup() {
  return prepareSessions(virtualUsers);
}
