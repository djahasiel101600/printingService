export const ATTRIBUTION_KEY = "printservice.attribution";

export interface SignupAttribution {
  signup_source: string;
  signup_campaign: string;
  signup_utm: Record<string, string>;
  promotion?: string;
}

const UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"] as const;

function readAttribution(): SignupAttribution {
  try {
    const value = sessionStorage.getItem(ATTRIBUTION_KEY);
    if (value) {
      const parsed = JSON.parse(value) as Partial<SignupAttribution>;
      return {
        signup_source: parsed.signup_source || "website",
        signup_campaign: parsed.signup_campaign || "",
        signup_utm: parsed.signup_utm || {},
        promotion: parsed.promotion || undefined,
      };
    }
  } catch {
    // Storage can be unavailable in private browsing; attribution is optional.
  }
  return { signup_source: "website", signup_campaign: "", signup_utm: {} };
}

export function captureAttribution(search: URLSearchParams): SignupAttribution {
  const current = readAttribution();
  const utm = { ...current.signup_utm };
  for (const key of UTM_KEYS) {
    const value = search.get(key)?.trim();
    if (value) utm[key] = value.slice(0, 120);
  }
  const promotion = search.get("promotion")?.trim() || current.promotion;
  const next: SignupAttribution = {
    signup_source: utm.utm_source || current.signup_source,
    signup_campaign: utm.utm_campaign || promotion || current.signup_campaign,
    signup_utm: utm,
    promotion,
  };
  try {
    sessionStorage.setItem(ATTRIBUTION_KEY, JSON.stringify(next));
  } catch {
    // Attribution must never prevent navigation or checkout.
  }
  return next;
}

export function getSignupAttribution(): SignupAttribution {
  return readAttribution();
}

export function getOrderAttribution(): Record<string, string> {
  const { signup_utm } = readAttribution();
  return {
    utm_source: signup_utm.utm_source || "",
    utm_medium: signup_utm.utm_medium || "",
    utm_campaign: signup_utm.utm_campaign || "",
    utm_content: signup_utm.utm_content || "",
  };
}
