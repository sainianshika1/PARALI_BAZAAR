import { t } from "./locale";
const base = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, "");
export const demo = !base;
const key = "winterstubble-market-v1";

const sample = {
  farmers: [
    {
      id: 1,
      name: "Gurpreet Singh",
      contact: "9876543210",
      location: "Ludhiana, Punjab",
    },
  ],
  owners: [
    {
      id: 1,
      industry_name: "GreenFuel Biomass",
      industry_type: "Biomass energy",
      contact: "9811223344",
      location: "Ludhiana, Punjab",
    },
  ],
  session: { farmer: null, owner: null },
  residues: [
    {
      id: 1,
      farmer_id: 1,
      crop_type: "Paddy",
      quantity: 12,
      harvest_date: "2025-11-08",
      storage_conditions: t("Covered"),
    },
  ],
  requirements: [
    {
      id: 1,
      owner_id: 1,
      crop_type: "Paddy",
      quantity: 20,
      price: 1800,
      quality_requirements: "Dry and free of visible contamination",
    },
  ],
  orders: [
    {
      id: 1,
      residue_id: 1,
      requirement_id: 1,
      offered_price: 1800,
      accepted_quantity: 8,
      status: "pending",
    },
  ],
};
const liveState = {
  farmers: [],
  owners: [],
  residues: [],
  requirements: [],
  orders: [],
  session: { farmer: null, owner: null },
};

export function normalizePhone(value) {
  const digits = String(value ?? "").replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("91")) return digits.slice(2);
  if (digits.length === 11 && digits.startsWith("0")) return digits.slice(1);
  return digits;
}

export function isValidPhone(value) {
  return normalizePhone(value).length === 10;
}

export const getState = () => {
  const saved = localStorage.getItem(key + (demo ? "-demo" : "-" + base));
  try {
    const parsed = saved
      ? JSON.parse(saved)
      : structuredClone(demo ? sample : liveState);
    const merged = {
      ...structuredClone(demo ? sample : liveState),
      ...parsed,
      session: {
        farmer: null,
        owner: null,
        ...(parsed?.session ?? {}),
      },
    };
    if (demo) {
      merged.farmers = merged.farmers.map((item) =>
        item.id === 1 && !item.contact ? { ...item, contact: "9876543210" } : item,
      );
      merged.owners = merged.owners.map((item) =>
        item.id === 1 && !item.contact ? { ...item, contact: "9811223344" } : item,
      );
    }
    return merged;
  } catch {
    return structuredClone(demo ? sample : liveState);
  }
};
function save(state) {
  localStorage.setItem(
    key + (demo ? "-demo" : "-" + base),
    JSON.stringify(state),
  );
}
export const money = (value) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(value);
export const number = (value) =>
  new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(value);

async function request(path, method = "GET", data) {
  const multipart = data instanceof FormData;
  const response = await fetch(base + path, {
    method,
    headers:
      data && !multipart ? { "Content-Type": "application/json" } : undefined,
    body: data ? (multipart ? data : JSON.stringify(data)) : undefined,
    signal: AbortSignal.timeout(30000),
  }).catch(() => {
    throw new Error(
      t("Could not reach the server. Check your connection and try again."),
    );
  });
  const result = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = result?.detail;
    throw new Error(
      Array.isArray(detail)
        ? detail.map((issue) => issue.msg).join(". ")
        : typeof detail === "string"
          ? detail
          : t("The server could not complete this request. Try again."),
    );
  }
  if (result === null && response.status !== 204)
    throw new Error(t("The API returned an unexpected response."));
  return result;
}

async function create(path, table, data) {
  const normalizedData =
    table === "farmers" || table === "owners"
      ? { ...data, contact: normalizePhone(data.contact ?? data.phone) }
      : data;
  if (table === "farmers" || table === "owners") {
    if (!isValidPhone(normalizedData.contact))
      throw new Error(t("Enter a valid 10-digit phone number."));
    if (
      demo &&
      getState()[table].some(
        (item) =>
          normalizePhone(item.contact ?? item.phone) === normalizedData.contact,
      )
    ) {
      throw new Error(
        t("An account with this phone number already exists. Please log in."),
      );
    }
  }
  const result = demo
    ? { id: crypto.randomUUID() }
    : await request(path, "POST", normalizedData);
  const id =
    result?.id ??
    result?.[
      {
        farmers: "farmer_id",
        owners: "owner_id",
        residues: "residue_id",
        requirements: "requirement_id",
        orders: "order_id",
      }[table]
    ];
  if (id == null)
    throw new Error(
      t(
        "The API did not return a record ID. Check the saved record before resubmitting.",
      ),
    );
  const record = { ...normalizedData, ...result, id };
  const state = getState();
  state[table].push(record);
  if (table === "farmers") state.session.farmer = id;
  if (table === "owners") state.session.owner = id;
  save(state);
  return record;
}

function match(role, id) {
  const { requirements, residues, owners, farmers } = getState();
  const isFarmer = role === "farmer";
  const own = isFarmer
    ? residues.filter((item) => item.farmer_id === id)
    : requirements.filter((item) => item.owner_id === id);
  const candidates = isFarmer ? requirements : residues;
  return candidates
    .filter((item) => own.some((record) => record.crop_type === item.crop_type))
    .map((item) => ({
      ...item,
      ...(isFarmer
        ? {
            requirement_id: item.id,
            ...owners.find((owner) => owner.id === item.owner_id),
          }
        : {
            residue_id: item.id,
            ...farmers.find((farmer) => farmer.id === item.farmer_id),
          }),
    }))
    .sort((a, b) => (isFarmer ? b.price - a.price : b.quantity - a.quantity));
}

const afterToday = (date) =>
  Math.ceil((new Date(date + "T23:59:59") - Date.now()) / 86400000);
const pendingOtps = new Map();

export const api = {
  requestOtp: async (role, phone) => {
    const cleanPhone = normalizePhone(phone);
    if (!isValidPhone(cleanPhone))
      throw new Error(t("Enter a valid 10-digit phone number."));
    if (!demo)
      return request("/auth/request-otp", "POST", { role, phone: cleanPhone });

    const table = role === "farmer" ? "farmers" : "owners";
    const account = getState()[table].find(
      (item) => normalizePhone(item.contact ?? item.phone) === cleanPhone,
    );
    if (!account) {
      const error = new Error(
        t("No account found for this phone number. Please register first."),
      );
      error.code = "NOT_FOUND";
      throw error;
    }
    const otp = String(Math.floor(100000 + Math.random() * 900000));
    pendingOtps.set(`${role}:${cleanPhone}`, {
      otp,
      expiresAt: Date.now() + 5 * 60 * 1000,
    });
    return { demo_otp: otp, phone: cleanPhone };
  },
  verifyOtp: async (role, phone, otp) => {
    const cleanPhone = normalizePhone(phone);
    const cleanOtp = String(otp ?? "").trim();
    if (!isValidPhone(cleanPhone))
      throw new Error(t("Enter a valid 10-digit phone number."));
    if (!/^\d{4,6}$/.test(cleanOtp))
      throw new Error(t("Enter the 6-digit OTP."));

    const table = role === "farmer" ? "farmers" : "owners";
    if (!demo) {
      const result = await request("/auth/verify-otp", "POST", {
        role,
        phone: cleanPhone,
        otp: cleanOtp,
      });
      const profile = result?.profile ?? result?.[role] ?? result;
      const id = profile?.id ?? result?.[role + "_id"];
      if (id == null)
        throw new Error(t("The API did not return a user profile."));
      const state = getState();
      const record = { ...profile, id, contact: cleanPhone };
      const existingIndex = state[table].findIndex(
        (item) => String(item.id) === String(id),
      );
      if (existingIndex >= 0) state[table][existingIndex] = record;
      else state[table].push(record);
      state.session[role] = id;
      save(state);
      return record;
    }

    const entry = pendingOtps.get(`${role}:${cleanPhone}`);
    if (!entry || Date.now() > entry.expiresAt)
      throw new Error(t("OTP expired. Please request a new OTP."));
    if (entry.otp !== cleanOtp)
      throw new Error(t("Incorrect OTP. Check the code and try again."));
    pendingOtps.delete(`${role}:${cleanPhone}`);

    const state = getState();
    const account = state[table].find(
      (item) => normalizePhone(item.contact ?? item.phone) === cleanPhone,
    );
    if (!account)
      throw new Error(
        t("No account found for this phone number. Please register first."),
      );
    state.session[role] = account.id;
    save(state);
    return account;
  },
  logout: (role) => {
    const state = getState();
    state.session[role] = null;
    save(state);
  },
  registerFarmer: (data) => create("/farmers", "farmers", data),
  registerOwner: (data) => create("/owners", "owners", data),
  addResidue: (data) => create("/farmers/residue", "residues", data),
  addRequirement: (data) =>
    create("/owners/requirements", "requirements", data),
  farmer: async (id) =>
    demo
      ? getState().farmers.find((item) => item.id === id)
      : request("/farmers/" + encodeURIComponent(id)),
  estimate: async (data) =>
    demo
      ? {
          estimated_quantity:
            data.land_area * data.crop_yield * data.residue_ratio,
        }
      : request("/predict/residue", "POST", data),
  risk: async (data) => {
    if (!demo) return request("/predict/risk", "POST", data);
    const days = afterToday(data.field_clearing_deadline);
    return {
      risk_level: days <= 3 ? "High" : days <= 7 ? "Medium" : "Low",
      recommendation: t(
        "Contact a buyer early and agree on a collection date.",
      ),
    };
  },
  quality: async (file, harvestDate, storage) => {
    if (demo)
      return {
        grade: t("Example report"),
        observations: [
          t("Dry appearance"),
          t("No visible contamination in this example"),
        ],
        compatible_industries: ["Biomass energy", t("Pellet manufacturing")],
      };
    const form = new FormData();
    form.append("file", file);
    form.append("harvest_date", harvestDate);
    form.append("storage_conditions", storage);
    return request("/quality/analyze", "POST", form);
  },
  matches: async (role, id) => {
    if (demo) return match(role, id);
    const result = await request(
      "/matches/" + role + "/" + encodeURIComponent(id),
    );
    if (Array.isArray(result)) return result;
    const matches = result?.matches ?? result?.recommendations;
    if (!Array.isArray(matches))
      throw new Error(t("The API returned an unexpected matches response."));
    return matches;
  },
  offer: (data) => create("/orders", "orders", { ...data, status: "pending" }),
  orderStatus: async (id, status) => {
    const result = demo
      ? null
      : await request(
          "/orders/" + encodeURIComponent(id) + "/status",
          "PATCH",
          { status },
        );
    const state = getState();
    state.orders = state.orders.map((order) =>
      String(order.id) === String(id) ? { ...order, status, ...result } : order,
    );
    save(state);
  },
  recommend: async (data) =>
    demo
      ? {
          recommendation:
            data.role === "farmer"
              ? t(
                  "Keep your residue covered and compare offers before accepting. Confirm your field-clearing date with the buyer.",
                )
              : t(
                  "Start with farmers who have the crop and quantity you need. Check quality in person before completing an order.",
                ),
        }
      : request("/agent/recommend", "POST", data),
  impact: async () => {
    if (!demo) return request("/impact");
    const { orders, residues } = getState();
    const completed = orders.filter((order) => order.status === "completed");
    return {
      total_residue_collected: completed.reduce(
        (sum, item) => sum + Number(item.accepted_quantity),
        0,
      ),
      total_farmer_earnings: completed.reduce(
        (sum, item) => sum + item.accepted_quantity * item.offered_price,
        0,
      ),
      farmers_connected: new Set(
        completed
          .map(
            (item) =>
              residues.find((residue) => residue.id === item.residue_id)
                ?.farmer_id,
          )
          .filter(Boolean),
      ).size,
    };
  },
};

export async function readOrders(role, id) {
  if (demo) return getState().orders;
  const query = new URLSearchParams({ [role + "_id"]: id });
  const result = await request("/orders?" + query);
  const orders = Array.isArray(result) ? result : result?.orders;
  if (!Array.isArray(orders))
    throw new Error(t("The API returned an unexpected orders response."));
  const normalized = orders.map((order) => ({
    ...order,
    id: order.id ?? order.order_id,
    [role + "_id"]: id,
  }));
  const state = getState();
  const serverIds = new Set(normalized.map((order) => String(order.id)));
  state.orders = [
    ...state.orders.filter((order) => !serverIds.has(String(order.id))),
    ...normalized,
  ];
  save(state);
  return normalized;
}
