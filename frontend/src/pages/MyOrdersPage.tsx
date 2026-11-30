import { useState } from "react";
import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, PackageOpen } from "lucide-react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { AsyncBoundary } from "@/components/AsyncBoundary";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { useAuth } from "@/components/auth";
import { api, apiErrorMessage, loadGuestOrders, removeGuestOrder } from "@/lib/api";
import { claimGuestOrders } from "@/lib/promotions";
import type { CustomerOrderListItem, Order, Paginated } from "@/lib/types";

const PAGE_SIZE = 20;

export default function MyOrdersPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const guestRefs = loadGuestOrders();
  const [page, setPage] = useState(1);
  const claimMutation = useMutation({
    mutationFn: () => claimGuestOrders(),
    onSuccess: (data) => {
      const claimed = new Set(data.claimed_orders);
      for (const ref of guestRefs) {
        if (claimed.has(ref.tracking_id)) removeGuestOrder(ref.id);
      }
      toast.success(data.count > 0 ? `${data.count} guest order${data.count === 1 ? "" : "s"} added to your account.` : "No matching guest orders found.");
      queryClient.invalidateQueries({ queryKey: ["my-orders"] });
      queryClient.invalidateQueries({ queryKey: ["order"] });
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  // Signed in: one request for the account's orders.
  const myOrdersQuery = useQuery({
    queryKey: ["my-orders", page],
    enabled: !!user,
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data } = await api.get<Paginated<CustomerOrderListItem>>(
        "/orders/mine/",
        { params: { page, page_size: PAGE_SIZE } },
      );
      return data;
    },
  });

  // Guest: the order-scoped cookie authorizes only the order most recently
  // created or verified. Other saved references remain available through Track.
  const guestQueries = useQueries({
    queries: guestRefs.map((ref) => ({
      queryKey: ["order", String(ref.id), `guest:${ref.id}`],
      retry: false,
      queryFn: async () => {
        const { data } = await api.get<Order>(`/orders/${ref.id}/`);
        return data;
      },
    })),
  });

  const guestOrders = guestQueries
    .map((q, i) => ({ q, ref: guestRefs[i] }))
    .filter((e) => e.q.isSuccess && e.q.data)
    .map((e) => e.q.data as Order)
    .sort((a, b) => (a.created_at < b.created_at ? 1 : -1));

  const orders: (CustomerOrderListItem | Order)[] = user
    ? myOrdersQuery.data?.results ?? []
    : guestOrders;
  const isLoading = user
    ? myOrdersQuery.isLoading
    : guestQueries.some((q) => q.isPending && q.isFetching);

  return (
    <div className="space-y-6">
      <PageHeader
        title="My Orders"
        description={
          !user && "Orders placed on this device without an account."
        }
        actions={
          <Button asChild>
            <Link to="/order">
              <FileText className="h-4 w-4" />
              New Order
            </Link>
          </Button>
        }
      />

      {user && !user.email_verified && (
        <Alert>
          <AlertDescription>
            Verify your email to automatically link guest orders placed with {user.email}.{" "}
            <Link to="/verify-email" className="font-semibold underline">Verify email</Link>
          </AlertDescription>
        </Alert>
      )}
      {user?.email_verified && guestRefs.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-muted/40 p-4">
          <div>
            <p className="text-sm font-medium">Have guest orders on this device?</p>
            <p className="text-xs text-muted-foreground">Link orders placed with your account email to your order history.</p>
          </div>
          <Button variant="outline" onClick={() => claimMutation.mutate()} disabled={claimMutation.isPending}>
            {claimMutation.isPending ? "Linking…" : "Link guest orders"}
          </Button>
        </div>
      )}

      <AsyncBoundary
        isLoading={isLoading}
        error={user ? myOrdersQuery.error : null}
        isEmpty={(orders?.length ?? 0) === 0}
        onRetry={() => myOrdersQuery.refetch()}
        skeleton={
          <div className="space-y-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-24 w-full" />
            ))}
          </div>
        }
        empty={
          <EmptyState
            icon={PackageOpen}
            title={
              user
                ? "You haven't placed any orders yet"
                : "No orders on this device yet"
            }
            description={
              user
                ? "Upload a file, choose your settings, and we'll review it before printing."
                : "Orders placed without an account are saved on this device."
            }
            action={
              <div className="flex flex-wrap justify-center gap-3">
                <Button asChild>
                  <Link to="/order">Place your first order</Link>
                </Button>
                {!user && (
                  <Button asChild variant="outline">
                    <Link to="/login">Log in to see account orders</Link>
                  </Button>
                )}
              </div>
            }
          />
        }
      >
        <div className="space-y-3">
          {orders?.map((order) => (
            <Card key={order.id} className="transition-shadow hover:shadow-md">
              <CardHeader className="flex-row items-center justify-between space-y-0 pb-2">
                <div>
                  <CardTitle className="text-base">
                    <Link
                      to={`/orders/${order.id}`}
                      className="hover:underline"
                    >
                      {order.tracking_id}
                    </Link>
                  </CardTitle>
                  <p className="text-xs text-muted-foreground">
                    {new Date(order.created_at).toLocaleString()}
                  </p>
                </div>
                {/* No `display` override: the customer reads our wording, not
                    the backend's choice label. */}
                <StatusBadge status={order.status} />
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <div className="text-muted-foreground">
                  {"file_count" in order ? order.file_count : order.files.length} file(s) · ₱
                  {order.subtotal_peso.toFixed(2)}
                  {order.balance_due_peso > 0 && (
                    <span className="ml-2 text-attention">
                      (balance: ₱{order.balance_due_peso.toFixed(2)})
                    </span>
                  )}
                </div>
                <Button asChild variant="outline" size="sm">
                  <Link to={`/orders/${order.id}`}>View</Link>
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
        {user && myOrdersQuery.data && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-muted-foreground">
              {myOrdersQuery.data.count} order{myOrdersQuery.data.count === 1 ? "" : "s"}
            </p>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={!myOrdersQuery.data.previous || myOrdersQuery.isFetching}
                onClick={() => setPage((current) => Math.max(1, current - 1))}
              >
                Previous
              </Button>
              <span className="text-xs text-muted-foreground">
                Page {page} of {Math.max(1, Math.ceil(myOrdersQuery.data.count / PAGE_SIZE))}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={!myOrdersQuery.data.next || myOrdersQuery.isFetching}
                onClick={() => setPage((current) => current + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </AsyncBoundary>
    </div>
  );
}
