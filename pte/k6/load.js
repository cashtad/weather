import { prepareSessions } from './weather.js';

export { default, teardown } from './weather.js';

const peakUsers = 120;

export const options = {
  setupTimeout: '2m',
  scenarios: {
    load: {
      executor: 'ramping-vus',
      startVUs: 60,
      stages: [
        { target: 60, duration: '1m' },
        { target: 90, duration: '15s' },
        { target: 90, duration: '1m' },
        { target: peakUsers, duration: '15s' },
        { target: peakUsers, duration: '1m' },
        { target: 0, duration: '15s' },
      ],
    },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    'http_req_failed{scenario:load}': ['rate<0.01'],
    'http_req_duration{scenario:load}': ['p(95)<500'],
    'http_req_duration{scenario:load,name:GET /api/v1/weather/all}': ['p(95)<500'],
    'checks{scenario:load}': ['rate==1'],
  },
};

export function setup() {
  return prepareSessions(peakUsers);
}
