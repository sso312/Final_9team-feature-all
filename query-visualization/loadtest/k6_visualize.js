import http from "k6/http";
import { check } from "k6";

export const options = {
  scenarios: {
    burst_1000: {
      executor: "shared-iterations",
      vus: Number(__ENV.VUS || 100),
      iterations: Number(__ENV.ITERATIONS || 1000),
      maxDuration: __ENV.MAX_DURATION || "2m",
    },
  },
  thresholds: {
    checks: ["rate>0.95"],
    http_req_duration: ["p(95)<5000"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://localhost:8080";
const TEST_USER_PREFIX = __ENV.TEST_USER_PREFIX || "k6-user";

const payload = {
  user_query: "Show monthly mortality trend by gender",
  sql: "SELECT icu_admit_month, mortality_rate, gender FROM sample",
  include_insight: false,
  rows: [
    { icu_admit_month: "2024-01", mortality_rate: 0.12, gender: "M" },
    { icu_admit_month: "2024-02", mortality_rate: 0.10, gender: "F" },
    { icu_admit_month: "2024-03", mortality_rate: 0.15, gender: "M" },
    { icu_admit_month: "2024-04", mortality_rate: 0.11, gender: "F" },
  ],
};

export default function () {
  const res = http.post(`${BASE_URL}/visualize`, JSON.stringify(payload), {
    headers: {
      "Content-Type": "application/json",
      "x-user-id": `${TEST_USER_PREFIX}-${__VU}`,
    },
    timeout: __ENV.REQ_TIMEOUT || "25s",
  });

  check(res, {
    "status is 200 or 429": (r) => r.status === 200 || r.status === 429,
    "200 response has analyses": (r) => {
      if (r.status !== 200) return true;
      const body = JSON.parse(r.body);
      return Array.isArray(body.analyses);
    },
  });
}
