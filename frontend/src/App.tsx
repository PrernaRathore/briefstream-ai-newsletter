import { Routes, Route } from "react-router-dom";
import ClerkAuthProvider from "@/components/auth/ClerkAuthProvider";
import Protected from "@/components/Protected";
import { Toaster } from "@/components/ui/sonner";
import Home from "@/pages/Home";
import { SignInPage, SignUpPage } from "@/pages/Auth";
import Onboarding from "@/pages/Onboarding";
import Today, { BriefingView } from "@/pages/Today";
import { Archive, Settings } from "@/pages/Reader";
import Admin from "@/pages/Admin";

// One <Route> per page in src/pages; BrowserRouter already wraps this in main.tsx.
export default function App() {
  return (
    <ClerkAuthProvider>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/sign-in/*" element={<SignInPage />} />
        <Route path="/sign-up/*" element={<SignUpPage />} />
        <Route path="/onboarding" element={<Protected allowUnonboarded><Onboarding /></Protected>} />
        <Route path="/today" element={<Protected><Today /></Protected>} />
        <Route path="/archive" element={<Protected><Archive /></Protected>} />
        <Route path="/briefings/:id" element={<Protected><BriefingView /></Protected>} />
        <Route path="/settings" element={<Protected><Settings /></Protected>} />
        <Route path="/admin" element={<Protected admin><Admin /></Protected>} />
        <Route path="*" element={<Home />} />
      </Routes>
      <Toaster richColors />
    </ClerkAuthProvider>
  );
}
