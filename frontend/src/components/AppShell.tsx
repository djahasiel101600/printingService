import { useEffect, useState } from "react";
import {
  BarChart3,
  Check,
  ChevronDown,
  ClipboardCheck,
  ClipboardList,
  ContactRound,
  Store,
  FilePlus2,
  Gift,
  LayoutGrid,
  LogOut,
  MailCheck,
  Menu,
  PackageSearch,
  Settings,
  Tags,
  UserPlus,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "@/components/auth";
import BrandLogo from "@/components/BrandLogo";
import NotificationBell from "@/components/NotificationBell";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

type AuthUser = ReturnType<typeof useAuth>["user"];

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  /** Match the exact path only. Needed for parents like /admin, which would
   *  otherwise stay highlighted on every /admin/* page. */
  end?: boolean;
  /** Optional heading used to cluster staff links in the menu and drawer. */
  group?: string;
  /** Predicates keep role rules in one place instead of scattered JSX. */
  show: (user: AuthUser) => boolean;
}

const CUSTOMER_NAV: NavItem[] = [
  {
    to: "/order",
    label: "New order",
    icon: FilePlus2,
    show: (u) => !u?.is_shop_admin,
  },
  { to: "/track", label: "Track order", icon: PackageSearch, show: () => true },
  { to: "/catalogue", label: "Catalogue", icon: Store, show: () => true },
  // Guests have no order history, so don't offer a page that can't work for them.
  { to: "/orders", label: "My orders", icon: ClipboardList, show: (u) => !!u },
];

const STAFF_NAV: NavItem[] = [
  {
    to: "/admin",
    label: "Review queue",
    icon: ClipboardCheck,
    end: true,
    group: "Orders",
    show: (u) => !!u?.can_review_orders,
  },
  {
    to: "/admin/orders/new",
    label: "Create order for customer",
    icon: FilePlus2,
    group: "Orders",
    show: (u) => !!u?.is_shop_admin,
  },
  {
    to: "/admin/catalogue",
    label: "Catalogue",
    icon: Store,
    group: "Products",
    show: (u) => !!u?.is_shop_admin,
  },
  {
    to: "/admin/promotions",
    label: "Promotions",
    icon: Gift,
    group: "Products",
    show: (u) => !!u?.is_shop_admin,
  },
  {
    to: "/admin/pricing",
    label: "Pricing",
    icon: Tags,
    group: "Products",
    show: (u) => !!u?.is_shop_admin,
  },
  {
    to: "/admin/sales",
    label: "Sales",
    icon: BarChart3,
    group: "Business",
    show: (u) => !!u?.is_shop_admin,
  },
  {
    to: "/admin/settings",
    label: "API settings",
    icon: Settings,
    group: "Business",
    show: (u) => !!u?.is_shop_admin,
  },
  {
    to: "/admin/customers",
    label: "Customers",
    icon: ContactRound,
    group: "People",
    show: (u) => !!u?.is_shop_admin,
  },
  {
    to: "/admin/users",
    label: "Staff",
    icon: Users,
    group: "People",
    show: (u) => !!u?.is_shop_admin,
  },
];

function isPathActive(pathname: string, { to, end }: NavItem) {
  return end
    ? pathname === to
    : pathname === to || pathname.startsWith(`${to}/`);
}

/** Clusters consecutive items by `group`, keeping the original order. */
function groupItems(items: NavItem[]) {
  const groups: { label?: string; items: NavItem[] }[] = [];
  for (const item of items) {
    const last = groups[groups.length - 1];
    if (last && last.label === item.group) last.items.push(item);
    else groups.push({ label: item.group, items: [item] });
  }
  return groups;
}

/**
 * One style for every nav link. The drawer gets taller touch targets and a
 * left accent bar for the current page; the top bar gets a gold underline
 * so the active page reads at a glance, not just by a faint fill.
 * The top bar is a solid blue band (the shop artwork), so its links are
 * white-on-brand; the drawer stays a light panel, so it keeps the token
 * colours. Same component, two grounds — hence the `onBrand` split.
 */
function navClass(isActive: boolean, size: "bar" | "drawer" = "bar") {
  const onBrand = size === "bar";
  return cn(
    "relative flex items-center gap-2 px-3 text-sm transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2",
    size === "drawer"
      ? "min-h-11 rounded-lg py-2.5"
      : "rounded-pill py-2 whitespace-nowrap",
    onBrand ? "focus-visible:ring-white/70" : "focus-visible:ring-ring",
    isActive
      ? onBrand
        ? "bg-white/15 font-semibold text-white ring-1 ring-white/25 after:absolute after:inset-x-4 after:-bottom-[9px] after:h-0.5 after:rounded-full after:bg-gold"
        : "bg-accent font-medium text-accent-foreground before:absolute before:inset-y-2 before:left-0 before:w-1 before:rounded-full before:bg-primary"
      : onBrand
        ? "text-white/85 hover:bg-white/10 hover:text-white"
        : "text-muted-foreground hover:bg-accent/60 hover:text-foreground",
  );
}

function displayName(user: NonNullable<AuthUser>) {
  return user.first_name || user.email;
}

function initials(user: NonNullable<AuthUser>) {
  return displayName(user).trim().charAt(0).toUpperCase() || "?";
}

/** Role chip. `tone` follows the ground it sits on: the blue band needs light
 * ink on translucent fills, while the drawer and the account menu are light
 * panels and keep the token tints. */
function UserBadge({
  className,
  tone = "brand",
}: {
  className?: string;
  tone?: "brand" | "light";
}) {
  const { user } = useAuth();
  if (!user) return null;
  if (user.is_shop_admin) {
    return (
      <span
        className={cn(
          "rounded-pill px-2 py-0.5 text-xs font-bold leading-none",
          tone === "brand"
            ? "bg-gold text-gold-foreground"
            : "bg-primary/10 text-primary",
          className,
        )}
      >
        Staff
      </span>
    );
  }
  if (user.is_approver) {
    return (
      <span
        className={cn(
          "rounded-pill px-2 py-0.5 text-xs font-bold leading-none",
          tone === "brand"
            ? "bg-white/15 text-white ring-1 ring-white/25"
            : "bg-progress/15 text-progress",
          className,
        )}
      >
        Approver
      </span>
    );
  }
  return null;
}

function Avatar({
  user,
  tone = "brand",
  size = "sm",
}: {
  user: NonNullable<AuthUser>;
  tone?: "brand" | "light";
  size?: "sm" | "md";
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full font-bold",
        size === "md" ? "h-10 w-10 text-base" : "h-7 w-7 text-xs",
        tone === "brand"
          ? "bg-white/15 text-white ring-1 ring-white/25"
          : "bg-primary/10 text-primary ring-1 ring-primary/15",
      )}
    >
      {initials(user)}
    </span>
  );
}

function NavLinks({
  items,
  size = "bar",
  onNavigate,
}: {
  items: NavItem[];
  size?: "bar" | "drawer";
  onNavigate?: () => void;
}) {
  return (
    <>
      {items.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          className={({ isActive }) => navClass(isActive, size)}
        >
          {/* In the top bar, icons only appear when there is room for them. */}
          <Icon
            className={cn(
              "h-4 w-4 shrink-0",
              size === "bar" && "hidden lg:block",
            )}
            aria-hidden="true"
          />
          {label}
        </NavLink>
      ))}
    </>
  );
}

/**
 * Staff tools on desktop. Five inline links plus three customer links don't
 * fit at md, so they collapse into one menu, clustered by topic so a long
 * list is scannable. A lone link stays inline.
 */
function StaffMenu({ items }: { items: NavItem[] }) {
  const { pathname } = useLocation();

  if (items.length === 1) {
    return (
      <div className="hidden items-center border-l border-white/25 pl-3 md:flex">
        <NavLinks items={items} />
      </div>
    );
  }

  const activeItem = items.find((item) => isPathActive(pathname, item));
  const groups = groupItems(items);

  return (
    <div className="hidden items-center border-l border-white/25 pl-3 md:flex">
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="sm"
            className={cn(
              "group gap-1.5 rounded-pill text-white/90 hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-white/70",
              activeItem &&
                "bg-white/15 font-semibold text-white ring-1 ring-white/25",
            )}
          >
            {activeItem ? (
              <activeItem.icon className="h-4 w-4" aria-hidden="true" />
            ) : (
              <LayoutGrid className="h-4 w-4" aria-hidden="true" />
            )}
            {activeItem ? activeItem.label : "Staff tools"}
            <ChevronDown
              className="h-4 w-4 transition-transform duration-200 group-data-[state=open]:rotate-180 motion-reduce:transition-none"
              aria-hidden="true"
            />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-64">
          {groups.map((group, index) => (
            <div key={group.label ?? index}>
              {index > 0 && <DropdownMenuSeparator />}
              <DropdownMenuLabel className="text-xs font-semibold text-muted-foreground">
                {group.label ?? "Staff tools"}
              </DropdownMenuLabel>
              {group.items.map((item) => {
                const active = isPathActive(pathname, item);
                return (
                  <DropdownMenuItem
                    key={item.to}
                    asChild
                    className={cn(
                      "min-h-9 cursor-pointer",
                      active && "bg-accent font-medium text-accent-foreground",
                    )}
                  >
                    <Link
                      to={item.to}
                      aria-current={active ? "page" : undefined}
                    >
                      <item.icon
                        className={cn(
                          "h-4 w-4",
                          active ? "text-primary" : "text-muted-foreground",
                        )}
                        aria-hidden="true"
                      />
                      <span className="flex-1">{item.label}</span>
                      {active && (
                        <Check
                          className="h-4 w-4 text-primary"
                          aria-hidden="true"
                        />
                      )}
                    </Link>
                  </DropdownMenuItem>
                );
              })}
            </div>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}

function UserMenu({
  user,
  logout,
}: {
  user: NonNullable<AuthUser>;
  logout: () => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          className="group max-w-[14rem] gap-2 rounded-pill px-2 text-white/90 hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-white/70"
          aria-label={`Account menu for ${displayName(user)}`}
        >
          <Avatar user={user} />
          <span className="hidden truncate sm:inline">{displayName(user)}</span>
          <UserBadge className="hidden lg:inline" />
          <ChevronDown
            className="h-4 w-4 shrink-0 transition-transform duration-200 group-data-[state=open]:rotate-180 motion-reduce:transition-none"
            aria-hidden="true"
          />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="font-normal">
          <div className="flex items-center gap-3 py-1">
            <Avatar user={user} tone="light" size="md" />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="block min-w-0 truncate text-sm font-semibold">
                  {displayName(user)}
                </span>
                <UserBadge tone="light" />
              </div>
              <span className="block truncate text-xs text-muted-foreground">
                {user.email}
              </span>
            </div>
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild className="min-h-9 cursor-pointer">
          <Link to="/orders">
            <ClipboardList
              className="h-4 w-4 text-muted-foreground"
              aria-hidden="true"
            />
            My orders
          </Link>
        </DropdownMenuItem>
        {!user.email_verified && (
          <DropdownMenuItem asChild className="min-h-9 cursor-pointer">
            <Link to="/verify-email">
              <MailCheck
                className="h-4 w-4 text-muted-foreground"
                aria-hidden="true"
              />
              <span className="flex-1">Verify email</span>
              {/* A quiet nudge so the unfinished step is noticed. */}
              <span
                aria-hidden="true"
                className="h-2 w-2 rounded-full bg-gold"
              />
            </Link>
          </DropdownMenuItem>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={logout} className="min-h-9 cursor-pointer">
          <LogOut
            className="h-4 w-4 text-muted-foreground"
            aria-hidden="true"
          />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function AuthButtons({ className }: { className?: string }) {
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <Button
        asChild
        variant="ghost"
        size="sm"
        className="rounded-pill text-white/85 hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-white/70"
      >
        <Link to="/login">Log in</Link>
      </Button>
      {/* The one gold pill in the chrome: signing up is the shop's prize. */}
      <Button asChild size="sm" variant="gold">
        <Link to="/register">Sign up</Link>
      </Button>
    </div>
  );
}

export default function AppShell() {
  const { user, logout } = useAuth();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const location = useLocation();

  // A route change must not leave the drawer covering the page it navigated to.
  // It also shouldn't leave the new page scrolled to where the last one ended.
  useEffect(() => {
    setDrawerOpen(false);
    if (!location.hash) window.scrollTo({ top: 0 });
  }, [location.pathname, location.hash]);

  // The header only casts a shadow once content slides beneath it, so the
  // top of each page stays flat and calm.
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const customerNav = CUSTOMER_NAV.filter((item) => item.show(user));
  const staffNav = STAFF_NAV.filter((item) => item.show(user));
  const staffGroups = groupItems(staffNav);
  const closeDrawer = () => setDrawerOpen(false);

  return (
    <div className="flex min-h-screen flex-col">
      {/* Keyboard users can jump past navigation on every page. */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-pill focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-bold focus:text-primary focus:shadow-brand focus:outline-none focus:ring-2 focus:ring-gold"
      >
        Skip to main content
      </a>

      {/* The shop's blue band, closed off with the artwork's gold base line. */}
      <header
        className={cn(
          "brand-gradient brand-base-line sticky top-0 z-40 text-primary-foreground transition-shadow duration-200 motion-reduce:transition-none",
          scrolled ? "shadow-brand" : "shadow-none",
        )}
      >
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-2 px-4">
          {/* Below md the navigation lives in the drawer, so the trigger shows. */}
          <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
            <SheetTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="-ml-2 h-10 w-10 text-white/90 hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-white/70 md:hidden"
                aria-label="Open navigation menu"
              >
                <Menu className="h-5 w-5" aria-hidden="true" />
              </Button>
            </SheetTrigger>
            <SheetContent
              side="left"
              className="flex w-72 max-w-[85vw] flex-col gap-0 pb-[max(1rem,env(safe-area-inset-bottom))]"
            >
              <SheetHeader className="border-b pb-4 text-left">
                <SheetTitle>
                  <Link
                    to="/"
                    onClick={closeDrawer}
                    className="flex items-center gap-2.5 rounded-md text-lg font-extrabold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {/* The drawer panel is pale, so the artwork needs no plate. */}
                    <BrandLogo variant="mark" height={26} label="" className="shrink-0" />
                    <span>
                      Print<span className="text-primary">Easy</span>
                    </span>
                  </Link>
                </SheetTitle>
                <SheetDescription className="sr-only">
                  Site navigation
                </SheetDescription>
              </SheetHeader>

              {/* Only the nav scrolls, so the account section stays in reach. */}
              <div className="mt-4 flex-1 overflow-y-auto overscroll-contain pr-1">
                <nav aria-label="Main" className="flex flex-col gap-1">
                  <NavLinks
                    items={customerNav}
                    size="drawer"
                    onNavigate={closeDrawer}
                  />
                </nav>
                {staffNav.length > 0 && (
                  <nav aria-label="Staff" className="mt-5 border-t pt-4">
                    <div className="flex flex-col gap-4">
                      {staffGroups.map((group, index) => (
                        <div
                          key={group.label ?? index}
                          className="flex flex-col gap-1"
                        >
                          <p className="px-3 text-xs font-semibold text-muted-foreground">
                            {group.label ?? "Staff tools"}
                          </p>
                          <NavLinks
                            items={group.items}
                            size="drawer"
                            onNavigate={closeDrawer}
                          />
                        </div>
                      ))}
                    </div>
                  </nav>
                )}
              </div>

              <div className="border-t pt-4">
                {user ? (
                  <div className="space-y-3">
                    <div className="flex items-center gap-3 rounded-lg bg-muted/50 p-2.5">
                      <Avatar user={user} tone="light" size="md" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-sm font-semibold">
                            {displayName(user)}
                          </span>
                          <UserBadge tone="light" />
                        </div>
                        <span className="block truncate text-xs text-muted-foreground">
                          {user.email}
                        </span>
                      </div>
                    </div>
                    <Button
                      variant="outline"
                      className="min-h-11 w-full"
                      onClick={() => {
                        closeDrawer();
                        logout();
                      }}
                    >
                      <LogOut className="h-4 w-4" aria-hidden="true" />
                      Log out
                    </Button>
                  </div>
                ) : (
                  <div className="flex gap-2">
                    <Button
                      asChild
                      variant="outline"
                      className="min-h-11 flex-1"
                    >
                      <Link to="/login" onClick={closeDrawer}>
                        Log in
                      </Link>
                    </Button>
                    <Button asChild className="min-h-11 flex-1">
                      <Link to="/register" onClick={closeDrawer}>
                        <UserPlus className="h-4 w-4" aria-hidden="true" />
                        Sign up
                      </Link>
                    </Button>
                  </div>
                )}
              </div>
            </SheetContent>
          </Sheet>

          {/* The wordmark stays visible on phones so the brand is never lost. */}
          <Link
            to="/"
            className="flex shrink-0 items-center gap-2 rounded-pill pr-2 text-base font-extrabold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/70"
          >
            {/* Navy ink on the blue band would vanish, hence the white plate. The
                wordmark stays as text because a lockup this short is unreadable. */}
            <BrandLogo variant="mark" tone="on-brand" height={24} label="" className="shrink-0" />
            <span>
              Print<span className="text-gold">Easy</span>
            </span>
          </Link>

          <nav
            aria-label="Main"
            className="ml-4 hidden items-center gap-1 md:flex"
          >
            <NavLinks items={customerNav} />
          </nav>
          {staffNav.length > 0 && <StaffMenu items={staffNav} />}

          <div className="ml-auto flex items-center gap-2">
            {user ? (
              <>
                {/* New-order alerts, beside the account that receives them. */}
                {user.can_review_orders && <NotificationBell />}
                <UserMenu user={user} logout={logout} />
              </>
            ) : (
              // On phones, auth lives in the drawer; the bar stays uncluttered.
              <AuthButtons className="hidden md:flex" />
            )}
          </div>
        </div>
      </header>

      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto w-full max-w-6xl flex-1 scroll-mt-16 px-4 py-6 focus:outline-none sm:py-8 lg:py-10"
      >
        <Outlet />
      </main>

      <footer className="mt-auto border-t border-primary/15 bg-card/70 py-6 text-center text-xs text-muted-foreground">
        <p className="mx-auto flex max-w-6xl items-center justify-center gap-2 px-4">
          <ClipboardCheck
            className="h-4 w-4 shrink-0 text-primary/70"
            aria-hidden="true"
          />
          <span>PrintEasy. Every order is checked by a person before it prints.</span>
        </p>
      </footer>
    </div>
  );
}