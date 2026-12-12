import { createContext } from "react";
import type { AuthResponse, User, UserRole } from "../services/authService";

export type AuthContextType = {
  user: User | null;
  token: string | null;
  role: UserRole | null;
  loading: boolean;
  login: (
    phone: string,
    password: string,
    expectedRole: UserRole
  ) => Promise<User>;
  completeLogin: (response: AuthResponse, expectedRole: UserRole) => User;
  updateUser: (user: User) => void;
  logout: () => void;
};

export const AuthContext = createContext<AuthContextType | undefined>(
  undefined
);
