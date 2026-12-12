import { apiRequest } from "./api";

export type User = {
  id: number;
  full_name: string;
  email: string | null;
  phone_number: string;
  preferred_language: string;
  is_active: boolean;
  is_verified: boolean;
};

export type UserRole = "farmer" | "officer" | "admin";

export type AuthResponse = {
  access_token: string;
  token_type: string;
  user: User;
};

export type OTPStartResponse = {
  requires_otp: true;
  challenge_id: string;
  masked_email: string;
  message: string;
};

export type FarmerSMSOTPStartResponse = {
  otp_required: true;
  channel: "sms";
  role: "farmer";
  challenge_id: string;
  masked_phone: string;
  message: string;
};

export type LoginResponse = AuthResponse | OTPStartResponse | FarmerSMSOTPStartResponse;

export async function login(
  phone_number: string,
  password: string
): Promise<LoginResponse> {
  return apiRequest<LoginResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ phone_number, password }),
  });
}

export async function verifyOfficerLogin(challenge_id: string, code: string): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/v1/auth/login/verify", {
    method: "POST", body: JSON.stringify({ challenge_id, code }),
  });
}

export async function verifyFarmerLoginOtp(challenge_id: string, code: string): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/v1/auth/verify-otp", {
    method: "POST", body: JSON.stringify({ challenge_id, code }),
  });
}

export async function resendFarmerLoginOtp(challenge_id: string): Promise<FarmerSMSOTPStartResponse> {
  return apiRequest<FarmerSMSOTPStartResponse>("/api/v1/auth/resend-otp", {
    method: "POST", body: JSON.stringify({ challenge_id }),
  });
}

export async function startAdminLogin(phone_number: string, password: string): Promise<OTPStartResponse> {
  return apiRequest<OTPStartResponse>("/api/v1/auth/admin/login", {
    method: "POST", body: JSON.stringify({ phone_number, password }),
  });
}

export async function verifyAdminLogin(challenge_id: string, code: string): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/v1/auth/admin/login/verify", {
    method: "POST", body: JSON.stringify({ challenge_id, code }),
  });
}

export async function getCurrentUser(
  token: string
): Promise<User> {
  return apiRequest<User>(
    "/api/v1/auth/me",
    { method: "GET" },
    token
  );
}

export async function registerFarmer(payload: {
  full_name: string;
  phone_number: string;
  email?: string;
  password: string;
  preferred_language: string;
  father_or_guardian_name?: string;
  village?: string;
  taluk?: string;
  district?: string;
  state?: string;
  postal_code?: string;
}): Promise<User> {
  return apiRequest<User>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function registerFarmerComplete(payload: FormData): Promise<User> {
  return apiRequest<User>("/api/v1/auth/register/complete", {
    method: "POST",
    body: payload,
  });
}
