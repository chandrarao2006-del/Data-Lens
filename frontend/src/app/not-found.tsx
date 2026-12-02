import Link from "next/link";
import { DataLensLogo } from "@/components/brand/DataLensLogo";
import { Button } from "@/components/ui/button";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background px-6 text-center text-foreground">
      <div className="max-w-md space-y-5 rounded-2xl border border-border bg-card p-8 shadow-sm">
        <div className="flex justify-center">
          <DataLensLogo variant="full" size={44} showTagline />
        </div>
        <h1 className="font-display text-2xl font-bold">Page not found</h1>
        <p className="text-base text-muted-foreground">
          We could not find that page. Go back to the home page to add your file or view your charts.
        </p>
        <Link href="/">
          <Button type="button" size="lg" className="mt-2">
            Go back home
          </Button>
        </Link>
      </div>
    </div>
  );
}
