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
      district: "Ludhiana",
      state: "Punjab",
    },
  ],
  bankAccounts: {},
  owners: [
    {
      id: 1,
      industry_name: "GreenFuel Biomass",
      industry_type: "Biomass energy",
      contact: "9811223344",
      location: "Ludhiana, Punjab",
      district: "Ludhiana",
      state: "Punjab",
      latitude: 30.901,
      longitude: 75.857,
    },
    {
      id: 2,
      industry_name: "Punjab AgriEnergy",
      industry_type: "Pellet manufacturing",
      contact: "9814002211",
      location: "Patiala, Punjab",
      district: "Patiala",
      state: "Punjab",
      latitude: 30.3398,
      longitude: 76.3869,
    },
    {
      id: 3,
      industry_name: "Malwa Straw Mills",
      industry_type: "Biomass briquettes",
      contact: "9872110044",
      location: "Amritsar, Punjab",
      district: "Amritsar",
      state: "Punjab",
      latitude: 31.634,
      longitude: 74.8723,
    },
  ],
  session: { farmer: null, owner: null },
  residues: [
    {
      id: 1,
      farmer_id: 1,
      crop_type: "Rice",
      state: "Punjab",
      district: "Ludhiana",
      quantity: 12,
      available_quantity_t: 12,
      asking_price_per_tonne_inr: 2200,
      harvest_date: "2025-11-08",
      storage_conditions: "Dry and covered",
    },
  ],
  requirements: [
    {
      id: 1,
      owner_id: 1,
      crop_type: "Rice",
      quantity: 20,
      price: 1800,
      latitude: 30.901,
      longitude: 75.857,
      deadline: "2026-12-28",
      quality_requirements: "Dry and free of visible contamination",
    },
    {
      id: 2,
      owner_id: 2,
      crop_type: "Rice",
      quantity: 35,
      price: 2150,
      latitude: 30.3398,
      longitude: 76.3869,
      deadline: "2026-12-30",
      quality_requirements: "Baled paddy straw, covered storage preferred",
    },
    {
      id: 3,
      owner_id: 3,
      crop_type: "Maize",
      quantity: 18,
      price: 1950,
      latitude: 31.634,
      longitude: 74.8723,
      deadline: "2026-12-29",
      quality_requirements: "Dry maize stalks for briquettes",
    },
  ],
  orders: [
    {
      id: 1,
      owner_id: 1,
      farmer_id: 1,
      residue_id: 1,
      requirement_id: 1,
      offered_quantity_t: 8,
      offered_price_per_tonne_inr: 1800,
      offered_price: 1800,
      accepted_quantity: 8,
      status: "offered",
    },
  ],
};
const liveState = {
  farmers: [],
  owners: [],
  residues: [],
  requirements: [],
  orders: [],
  bankAccounts: {},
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
      bankAccounts: parsed?.bankAccounts ?? {},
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

async function create(path, table, data, localExtras = {}) {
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
    ? {
        id: crypto.randomUUID(),
        ...(table === "orders" ? { status: "offered" } : {}),
      }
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
  const record = { ...normalizedData, ...localExtras, ...result, id };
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
  const candidates = isFarmer ? requirements : residues;
  return candidates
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
  addResidue: (data, localExtras = {}) =>
    create("/farmers/residue", "residues", data, localExtras),
  addRequirement: (data) =>
    create("/owners/requirements", "requirements", data),
  farmer: async (id) =>
    demo
      ? getState().farmers.find((item) => item.id === id)
      : request("/farmers/" + encodeURIComponent(id)),
  estimate: async (data) =>
    demo
      ? {
          status: "gross_estimate_only",
          estimates: {
            generated_residue_t: Number((data.land_area_ha * 5.2).toFixed(2)),
          },
        }
      : request("/predict/residue", "POST", data),
  risk: async (data) => {
    if (!demo) return request("/predict/risk", "POST", data);
    if (data?.latitude == null || data?.longitude == null) {
      return {
        status: "unavailable",
        message: t("Risk estimate unavailable."),
      };
    }
    return {
      status: "success",
      risk_level: "Lower",
      fire_risk_percentage: 24.5,
      prediction_date: new Date().toLocaleDateString("en-CA"),
      advisory_message: t(
        "Contact a buyer early and agree on a collection date.",
      ),
      limitations: [
        t(
          "Regional satellite active-fire estimate from weather and coordinates, not a guarantee about an individual farm.",
        ),
      ],
    };
  },
  quality: async (file, harvestDate, storage) => {
    if (demo)
      return {
        status: "visual_metrics_only",
        image_suitability: { status: "demo_example", warnings: [] },
        focus_analysis: { laplacian_variance: 145.2, possibly_blurry: false },
        exposure_analysis: { mean_brightness_0_255: 132.0 },
        color_analysis: { mean_saturation_0_255: 84.5 },
        visual_observations: [
          t("Demo visual metrics only (brightness and focus look clear in this example)."),
        ],
        limitations: [
          t(
            "Visual image measurements only. Does not measure moisture, mould, contamination, or residue grade.",
          ),
        ],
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
    const matches =
      result?.items ?? result?.matches ?? result?.recommendations;
    if (!Array.isArray(matches))
      throw new Error(t("The API returned an unexpected matches response."));
    return matches;
  },
  offer: (data) => create("/orders", "orders", data),
  orderStatus: async (id, status, actor_role, actor_id, extra = {}) => {
    const payload = {
      status,
      ...(actor_role ? { actor_role } : {}),
      ...(actor_id != null ? { actor_id } : {}),
      ...extra,
    };
    const result = demo
      ? null
      : await request(
          "/orders/" + encodeURIComponent(id) + "/status",
          "PATCH",
          payload,
        );
    const state = getState();
    let updatedOrder = null;
    state.orders = state.orders.map((order) => {
      if (String(order.id) !== String(id)) return order;
      updatedOrder = {
        ...order,
        ...payload,
        ...result,
        id: result?.id ?? order.id,
      };
      return updatedOrder;
    });
    save(state);
    return updatedOrder;
  },
  pickupAction: async (id, action, actor_role, actor_id, extra = {}) => {
    const payload = {
      action,
      actor_role,
      actor_id,
      ...extra,
    };

    if (!demo) {
      const result = await request(
        "/orders/" + encodeURIComponent(id) + "/pickup",
        "PATCH",
        payload,
      );
      const state = getState();
      let updatedOrder = null;
      state.orders = state.orders.map((order) => {
        if (String(order.id) !== String(id)) return order;
        updatedOrder = {
          ...order,
          ...result,
          id: result?.id ?? order.id,
        };
        return updatedOrder;
      });
      if (!updatedOrder && result?.id != null) {
        updatedOrder = { ...result };
        state.orders.push(updatedOrder);
      }
      save(state);
      return updatedOrder ?? result;
    }

    // Controlled local demo mirror of PATCH /orders/{id}/pickup
    const state = getState();
    let updatedOrder = null;
    let oneTimeOtp = null;
    state.orders = state.orders.map((order) => {
      if (String(order.id) !== String(id)) return order;
      const pickup = { ...(order.pickup ?? {}) };
      const now = new Date().toISOString();

      if (action === "inspection_passed") {
        pickup.stage = "weigh";
        pickup.inspection_status = "passed";
        pickup.checklist = extra.checklist ?? pickup.checklist;
        pickup.inspected_at = now;
      } else if (action === "inspection_rejected") {
        pickup.stage = "inspection_rejected";
        pickup.inspection_status = "rejected";
        pickup.reject_reason = extra.reason ?? "";
        pickup.checklist = extra.checklist ?? pickup.checklist;
        pickup.payout_status = "paused";
      } else if (action === "secure_funds_demo") {
        pickup.funds_status = "secured_simulated";
        pickup.payment_status = "paid_simulated";
        pickup.payment_method = extra.payment_method ?? "upi";
        pickup.payment_amount_inr = extra.payment_amount_inr;
        pickup.payment_ref =
          "TXN-DEMO-" +
          String(Date.now()).slice(-6) +
          Math.floor(10 + Math.random() * 89);
        pickup.payment_at = now;
        pickup.recipient_bank_label = extra.recipient_bank_label ?? null;
      } else if (action === "record_weights") {
        const empty = Number(extra.empty_weight_t);
        const loaded = Number(extra.loaded_weight_t);
        pickup.stage = "weigh";
        pickup.empty_weight_t = empty;
        pickup.loaded_weight_t = loaded;
        pickup.net_weight_t = Number((loaded - empty).toFixed(3));
        pickup.owner_weight_confirmed = actor_role === "owner";
        pickup.farmer_weight_confirmed = actor_role === "farmer";
      } else if (action === "confirm_weight") {
        if (actor_role === "owner") pickup.owner_weight_confirmed = true;
        if (actor_role === "farmer") pickup.farmer_weight_confirmed = true;
        if (pickup.owner_weight_confirmed && pickup.farmer_weight_confirmed) {
          pickup.stage = "otp";
          pickup.weight_confirmed_at = now;
        }
      } else if (action === "issue_pickup_otp") {
        oneTimeOtp = String(Math.floor(100000 + Math.random() * 900000));
        pickup.otp_issued = true;
        pickup.otp_issued_at = now;
        pickup.otp_hash_demo = btoa(oneTimeOtp);
      } else if (action === "verify_pickup_otp") {
        const entered = String(extra.otp ?? "").trim();
        if (pickup.otp_hash_demo && btoa(entered) !== pickup.otp_hash_demo) {
          throw new Error(
            t("Incorrect pickup OTP. Check with the farmer and try again."),
          );
        }
        pickup.stage = "done";
        pickup.otp_verified = true;
        pickup.otp_verified_at = now;
        pickup.payout_status = "released_simulated";
        delete pickup.otp_hash_demo;
        updatedOrder = {
          ...order,
          status: "completed",
          actual_quantity_delivered_t: Number(
            pickup.net_weight_t ??
              order.offered_quantity_t ??
              order.accepted_quantity ??
              0,
          ),
          delivery_confirmed: true,
          pickup,
        };
        return updatedOrder;
      } else if (action === "report_dispute") {
        pickup.stage = "disputed";
        pickup.dispute_reason = extra.reason ?? "";
        pickup.dispute_by = actor_role;
        pickup.dispute_at = now;
        pickup.payout_status = "paused";
      }

      updatedOrder = { ...order, pickup };
      return updatedOrder;
    });
    save(state);
    return oneTimeOtp
      ? { ...updatedOrder, pickup_otp: oneTimeOtp }
      : updatedOrder;
  },
  savePickupProgress: (id, patch) => {
    const state = getState();
    let updatedOrder = null;
    state.orders = state.orders.map((order) => {
      if (String(order.id) !== String(id)) return order;
      updatedOrder = {
        ...order,
        pickup: {
          ...(order.pickup ?? {}),
          ...patch,
        },
      };
      return updatedOrder;
    });
    save(state);
    return updatedOrder;
  },
  getBankAccount: (farmerId) => {
    if (farmerId == null) return null;
    return getState().bankAccounts?.[String(farmerId)] ?? null;
  },
  saveBankAccount: (farmerId, details) => {
    if (farmerId == null) throw new Error(t("Please log in first."));
    const accountNumber = String(details.account_number ?? "").replace(/\D/g, "");
    const confirmNumber = String(details.confirm_account_number ?? "").replace(/\D/g, "");
    const ifsc = String(details.ifsc ?? "").trim().toUpperCase();
    const holderName = String(details.holder_name ?? "").trim();
    const bankName = String(details.bank_name ?? "").trim();
    const upiId = String(details.upi_id ?? "").trim();

    if (!holderName) throw new Error(t("Enter the account holder name."));
    if (!bankName) throw new Error(t("Enter the bank name."));
    if (!/^\d{9,18}$/.test(accountNumber))
      throw new Error(t("Enter a valid bank account number (9 to 18 digits)."));
    if (accountNumber !== confirmNumber)
      throw new Error(t("Account numbers do not match."));
    if (!/^[A-Z]{4}0[A-Z0-9]{6}$/.test(ifsc))
      throw new Error(t("Enter a valid IFSC code (e.g. SBIN0001234)."));

    const last4 = accountNumber.slice(-4);
    const saved = {
      holder_name: holderName,
      bank_name: bankName,
      masked_account: "•••• •••• " + last4,
      last4,
      ifsc,
      upi_id: upiId || null,
      verified_demo: true,
      updated_at: new Date().toISOString(),
    };
    const state = getState();
    state.bankAccounts = {
      ...(state.bankAccounts ?? {}),
      [String(farmerId)]: saved,
    };
    save(state);
    return saved;
  },
  removeBankAccount: (farmerId) => {
    if (farmerId == null) return;
    const state = getState();
    if (state.bankAccounts) {
      delete state.bankAccounts[String(farmerId)];
      save(state);
    }
  },
  recordDemoPayment: (orderId, { method, amount, recipientBank }) => {
    const ref =
      "TXN-DEMO-" +
      String(Date.now()).slice(-6) +
      Math.floor(10 + Math.random() * 89);
    return api.savePickupProgress(orderId, {
      payment_status: "paid_simulated",
      payment_method: method,
      payment_amount_inr: amount,
      payment_ref: ref,
      payment_at: new Date().toISOString(),
      recipient_bank_label: recipientBank
        ? `${recipientBank.bank_name} (${recipientBank.masked_account})`
        : null,
    });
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
  presignUpload: ({ listing_id, content_type, file_size_bytes }) =>
    request("/uploads/presign", "POST", {
      listing_id,
      content_type,
      file_size_bytes,
    }),
  imageDownloadUrl: (listingId, objectKey) => {
    const query = new URLSearchParams({
      listing_id: String(listingId),
      object_key: String(objectKey),
    });
    return request("/uploads/download?" + query.toString());
  },
  uploadResidueImage: async (listingId, file) => {
    if (demo || !listingId || !file) return null;
    const presign = await request("/uploads/presign", "POST", {
      listing_id: listingId,
      content_type: file.type,
      file_size_bytes: file.size,
    });
    const formData = new FormData();
    Object.entries(presign.fields || {}).forEach(([k, v]) => {
      formData.append(k, v);
    });
    formData.append("file", file);
    const uploadResponse = await fetch(presign.upload_url, {
      method: presign.method || "POST",
      body: formData,
    });
    if (!uploadResponse.ok) {
      throw new Error(t("Could not upload the photo to storage."));
    }
    const updated = await request(
      "/farmers/residue/" + encodeURIComponent(listingId) + "/image",
      "PATCH",
      { object_key: presign.object_key },
    );
    const savedKey = updated?.image_reference ?? presign.object_key;
    try {
      const current = getState();
      const residues = (current.residues || []).map((item) =>
        String(item.id) === String(listingId)
          ? { ...item, image_reference: savedKey }
          : item,
      );
      save({ ...current, residues });
    } catch {
      // ignore local cache update errors
    }
    return updated;
  },
  priceRecommendation: async (listingId) => {
    if (demo) {
      return {
        status: "unavailable",
        recommended_price_per_tonne_inr: null,
        unavailable_reason: t(
          "Dynamic pricing requires a live backend connection and comparable buyer offers.",
        ),
      };
    }
    return request("/pricing/recommendation", "POST", {
      listing_id: listingId,
    });
  },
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
  const orders = Array.isArray(result)
    ? result
    : (result?.items ?? result?.orders);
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
