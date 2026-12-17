import { t } from "./locale";
const base = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, "");
export const demo = !base;
const key = "winterstubble-market-v1";

const sample = {
  farmers: [{ id: 1, name: "Gurpreet Singh", location: "Ludhiana, Punjab" }],
  owners: [
    {
      id: 1,
      industry_name: "GreenFuel Biomass",
      industry_type: "Biomass energy",
      location: "Ludhiana, Punjab",
    },
  ],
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
};

export const getState = () => {
  const saved = localStorage.getItem(key + (demo ? "-demo" : "-" + base));
  try {
    return saved
      ? JSON.parse(saved)
      : structuredClone(demo ? sample : liveState);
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
  const result = demo
    ? { id: crypto.randomUUID() }
    : await request(path, "POST", data);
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
  const record = { ...data, ...result, id };
  const state = getState();
  state[table].push(record);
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
export const api = {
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
