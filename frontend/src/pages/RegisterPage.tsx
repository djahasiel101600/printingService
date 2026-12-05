import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";

import { useAuth } from "@/components/auth";
import BrandLogo from "@/components/BrandLogo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiErrorMessage } from "@/lib/api";
import { getSignupAttribution } from "@/lib/attribution";

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "", first_name: "", last_name: "", phone: "", marketing_opt_in: false });
  const [loading, setLoading] = useState(false);

  function update(field: string, value: string | boolean) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const attribution = getSignupAttribution();
      await register({
        email: form.email,
        password: form.password,
        first_name: form.first_name,
        last_name: form.last_name,
        phone: form.phone || undefined,
        marketing_opt_in: form.marketing_opt_in,
        signup_source: attribution.signup_source,
        signup_campaign: attribution.signup_campaign,
        signup_utm: attribution.signup_utm,
        promotion: attribution.promotion,
      });
      toast.success("Account created! Check your email to verify it.");
      navigate(`/verify-email?email=${encodeURIComponent(form.email)}&sent=1`);
    } catch (err) {
      toast.error(apiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex justify-center">
      <Card className="w-full max-w-md overflow-hidden border-primary/15 shadow-brand">
        {/* Brand band header, same treatment as the flyer's blue title strip. */}
        <CardHeader className="brand-gradient text-primary-foreground">
          {/* Plated so the navy ink keeps its edge on the blue strip. */}
          <BrandLogo variant="lockup" tone="on-brand" height={48} className="w-fit" />
          <CardTitle>Create an account</CardTitle>
          <CardDescription className="text-primary-foreground/80">Save your details and track all your orders in one place.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="first_name">First name</Label>
                <Input id="first_name" value={form.first_name} onChange={(e) => update("first_name", e.target.value)} required />
              </div>
              <div className="space-y-2">
                <Label htmlFor="last_name">Last name</Label>
                <Input id="last_name" value={form.last_name} onChange={(e) => update("last_name", e.target.value)} required />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" value={form.email} onChange={(e) => update("email", e.target.value)} required autoComplete="email" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="phone">Phone (optional)</Label>
              <Input id="phone" type="tel" value={form.phone} onChange={(e) => update("phone", e.target.value)} autoComplete="tel" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                value={form.password}
                onChange={(e) => update("password", e.target.value)}
                required
                minLength={8}
                autoComplete="new-password"
              />
            </div>
            <div className="flex items-start gap-3 rounded-xl border border-primary/20 bg-primary/5 p-3">
              <Checkbox
                id="marketing-opt-in"
                checked={form.marketing_opt_in}
                onCheckedChange={(checked) => update("marketing_opt_in", checked === true)}
                className="mt-0.5"
              />
              <Label htmlFor="marketing-opt-in" className="font-normal leading-relaxed">
                Email me about new products and limited-time offers. Optional.
              </Label>
            </div>
            <p className="text-xs text-muted-foreground">
              We&apos;ll email a verification link. Verifying also links guest orders placed with this email to your account.
            </p>
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Creating account…" : "Sign up"}
            </Button>
            <p className="text-center text-sm text-muted-foreground">
              Already have an account?{" "}
              <Link to="/login" className="text-primary underline-offset-4 hover:underline">
                Log in
              </Link>
            </p>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
