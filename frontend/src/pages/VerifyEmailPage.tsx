import { useEffect, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Mail } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { useAuth } from "@/components/auth";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiErrorMessage, loadGuestOrders, removeGuestOrder } from "@/lib/api";
import { resendVerificationEmail, verifyEmail } from "@/lib/promotions";

export default function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const email = searchParams.get("email") ?? "";
  const justSent = searchParams.get("sent") === "1";
  const { user, refresh } = useAuth();
  const queryClient = useQueryClient();
  const verificationStarted = useRef(false);

  const verification = useMutation({
    mutationFn: () => verifyEmail(token),
    onSuccess: async (data) => {
      const claimed = new Set(data.claimed_orders);
      for (const ref of loadGuestOrders()) {
        if (claimed.has(ref.tracking_id)) removeGuestOrder(ref.id);
      }
      toast.success(data.detail);
      await refresh();
      queryClient.invalidateQueries({ queryKey: ["my-orders"] });
      queryClient.invalidateQueries({ queryKey: ["order"] });
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  const resend = useMutation({
    mutationFn: resendVerificationEmail,
    onSuccess: (data) => toast.success(data.detail),
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  useEffect(() => {
    if (token && !verificationStarted.current) {
      verificationStarted.current = true;
      verification.mutate();
    }
    // A token is single-use; run once when the page opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  if (token) {
    return (
      <div className="flex justify-center">
        <Card className="w-full max-w-md">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Mail className="h-5 w-5 text-primary" aria-hidden="true" />
              Verify your email
            </CardTitle>
            <CardDescription>Confirming your email address and linking any matching guest orders.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {verification.isPending && <p className="text-sm text-muted-foreground">Verifying…</p>}
            {verification.isError && (
              <Alert variant="destructive">
                <AlertDescription>
                  This verification link is invalid, expired, or already used. Log in and request a new link.
                </AlertDescription>
              </Alert>
            )}
            {verification.isSuccess && (
              <>
                <Alert>
                  <AlertDescription className="flex items-start gap-2">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                    <span>{verification.data.detail}</span>
                  </AlertDescription>
                </Alert>
                {verification.data.claimed_orders.length > 0 && (
                  <div className="space-y-2 text-sm">
                    <p className="font-medium">Guest orders added to your account:</p>
                    <ul className="list-inside list-disc text-muted-foreground">
                      {verification.data.claimed_orders.map((trackingId) => (
                        <li key={trackingId}>{trackingId}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <Button asChild className="w-full">
                  <Link to="/orders">View my orders</Link>
                </Button>
              </>
            )}
            {verification.isError && (
              <Button asChild variant="outline" className="w-full">
                <Link to="/login">Log in</Link>
              </Button>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="flex justify-center">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Mail className="h-5 w-5 text-primary" aria-hidden="true" />
            Check your inbox
          </CardTitle>
          <CardDescription>
            {email ? `We sent a verification link to ${email}.` : "We sent you an email verification link."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Alert>
            <AlertDescription>
              Open the link in that email to verify your account. Verified email is required for some promotional offers.
            </AlertDescription>
          </Alert>
          {justSent && <p className="text-sm text-muted-foreground">Can&apos;t find it? Check spam or resend below.</p>}
          {user && !user.email_verified && (
            <Button
              className="w-full"
              variant="outline"
              onClick={() => resend.mutate()}
              disabled={resend.isPending}
            >
              {resend.isPending ? "Sending…" : "Resend verification email"}
            </Button>
          )}
          {!user && (
            <Button asChild variant="outline" className="w-full">
              <Link to="/login">Log in to resend verification</Link>
            </Button>
          )}
          <Button asChild variant="ghost" className="w-full">
            <Link to="/">Continue browsing</Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
