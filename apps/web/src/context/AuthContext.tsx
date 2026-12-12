import {
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  login as loginApi,
  getCurrentUser,
  type AuthResponse,
  type User,
  type UserRole,
} from "../services/authService";
import { AuthContext } from "./AuthContextValue";

function getRoleFromToken(token: string): UserRole | null {
  try {
    const payload = token.split(".")[1];
    const normalized = payload
      .replace(/-/g, "+")
      .replace(/_/g, "/");

    const decoded = JSON.parse(atob(normalized));
    const role = decoded.role;

    if (
      role === "farmer" ||
      role === "officer" ||
      role === "admin"
    ) {
      return role;
    }

    return null;
  } catch {
    return null;
  }
}

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [user, setUser] = useState<User | null>(null);

  const [token, setToken] = useState<string | null>(
    () => localStorage.getItem("kig_token")
  );

  const [role, setRole] = useState<UserRole | null>(() => {
    const savedToken = localStorage.getItem("kig_token");
    return savedToken ? getRoleFromToken(savedToken) : null;
  });

  const [loading, setLoading] = useState(true);

  function logout() {
    localStorage.removeItem("kig_token");
    setToken(null);
    setUser(null);
    setRole(null);
  }

  useEffect(() => {
    let active = true;

    async function restoreSession() {
      if (!token) {
        if (active) setLoading(false);
        return;
      }

      try {
        const currentUser = await getCurrentUser(token);
        const currentRole = getRoleFromToken(token);

        if (active && currentRole) {
          setUser(currentUser);
          setRole(currentRole);
        } else if (active) {
          localStorage.removeItem("kig_token");
          setToken(null);
          setUser(null);
          setRole(null);
        }
      } catch {
        if (active) {
          localStorage.removeItem("kig_token");
          setToken(null);
          setUser(null);
          setRole(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void restoreSession();

    return () => {
      active = false;
    };
  }, [token]);

  async function authenticate(
    phone: string,
    password: string,
    expectedRole: UserRole
  ) {
    const response = await loginApi(phone, password);
    if ("requires_otp" in response || "otp_required" in response) {
      throw new Error("Complete the verification step before signing in.");
    }
    return completeSession(response, expectedRole);
  }

  function completeSession(response: AuthResponse, expectedRole: UserRole) {
    const actualRole = getRoleFromToken(response.access_token);

    if (!actualRole) {
      throw new Error("Unable to identify your account role.");
    }

    if (actualRole !== expectedRole) {
      throw new Error(
        `This account is registered as ${actualRole}, not ${expectedRole}.`
      );
    }

    localStorage.setItem("kig_token", response.access_token);

    setUser(response.user);
    setRole(actualRole);
    setToken(response.access_token);

    return response.user;
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        role,
        loading,
        login: authenticate,
        completeLogin: completeSession,
        updateUser: setUser,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
