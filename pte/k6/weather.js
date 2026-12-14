import { check, fail, sleep } from 'k6';
import exec from 'k6/execution';
import http from 'k6/http';

const api = __ENV.PTE_API_URL || 'http://frontend/api/v1';
const cities = JSON.parse(open('../cities.json'));
const json = { 'Content-Type': 'application/json' };

function readJson(response) {
  if (response.status !== 200) return null;
  try {
    return response.json();
  } catch {
    return null;
  }
}

function readFavorites(headers) {
  const favorites = readJson(http.get(`${api}/favorites`, { headers }));
  return check(favorites, { 'favorites list was loaded': Array.isArray }) ? favorites : null;
}

function viewForecast(city) {
  const forecast = readJson(http.get(`${api}/weather/all?lat=${city.lat}&lon=${city.lon}`, {
    tags: { name: 'GET /api/v1/weather/all', city: city.name },
  }));
  return check(forecast, {
    'selected city forecast was loaded': (body) => body?.lat === city.lat && body.lon === city.lon
      && Number.isFinite(body.current?.temp) && body.hourly?.length > 0 && body.daily?.length > 0,
  });
}

function removeFavorite(headers, favoriteId) {
  const response = http.del(`${api}/favorites/${favoriteId}`, null, {
    headers,
    tags: { name: 'DELETE /api/v1/favorites/{id}' },
  });
  check(response, { 'favorite was removed': (result) => result.status === 200 });
}

export function prepareSessions(virtualUsers) {
  const runId = `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  const sessions = Array.from({ length: virtualUsers }, (_, index) => {
    const account = JSON.stringify({
      email: `pte-${runId}-${index}@example.test`,
      password: `pte-baseline-${runId}`,
    });
    const response = http.post(`${api}/auth/register`, account, { headers: json });
    const token = readJson(response)?.token;
    if (typeof token !== 'string' || token.length === 0) {
      fail(`Registration of test user ${index + 1} failed (HTTP ${response.status})`);
    }
    return { headers: { ...json, Authorization: `Bearer ${token}` } };
  });

  for (const city of cities) {
    if (!viewForecast(city)) fail(`Could not warm the weather cache for ${city.name}`);
  }
  return sessions;
}

export default function (sessions) {
  const { headers } = sessions[exec.vu.idInTest - 1];
  const cityIndex = (exec.vu.idInTest - 1 + exec.vu.iterationInScenario) % cities.length;
  const city = cities[cityIndex];
  sleep(2);

  const favorites = readFavorites(headers);
  if (favorites === null || !viewForecast(city)) return;

  const saved = favorites.find((item) => item.lat === city.lat && item.lon === city.lon);
  if (saved) {
    removeFavorite(headers, saved.id);
    return;
  }

  const { name, country, lat, lon, displayName } = city;
  const favorite = readJson(http.post(`${api}/favorites`, JSON.stringify({
    name, country, lat, lon, displayName,
  }), { headers }));
  check(favorite, {
    'selected city was added to favorites': (item) => typeof item?.id === 'string' && item.lat === lat && item.lon === lon,
  });
}

export function teardown(sessions) {
  for (const { headers } of sessions) {
    const favorites = readFavorites(headers) || [];
    for (const favorite of favorites) {
      removeFavorite(headers, favorite.id);
    }
  }
}
