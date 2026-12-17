import { SignIn, SignUp } from "@clerk/react";
import { Logo } from "@/components/AppShell";

function AuthFrame({ children, testId, title }: { children: React.ReactNode; testId: string; title: string }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-background" data-testid={testId}>
      <div className="hidden lg:flex flex-col justify-between p-10 border-r border-border grid-bg relative overflow-hidden">
        <div className="absolute -bottom-40 -left-20 size-[480px] rounded-full bg-violet-600/20 blur-[120px]" />
        <Logo />
        <div className="relative">
          <p className="font-mono text-xs tracking-[0.3em] text-cyan-400">{title}</p>
          <p className="mt-3 text-3xl font-heading font-semibold tracking-tight max-w-md">Every incident teaches. Every resolution makes us smarter.</p>
          <p className="mt-3 text-sm text-muted-foreground max-w-md">Your incident history and Hindsight memories are private to your account.</p>
        </div>
        <p className="relative font-mono text-[10px] text-muted-foreground">Passwords are hashed and verified by the identity service; sessions use signed, short-lived JWTs.</p>
      </div>
      <div className="flex flex-col items-center justify-center p-6 gap-6">
        <div className="lg:hidden"><Logo /></div>
        {children}
      </div>
    </div>
  );
}

export function SignInPage() {
  return (
    <AuthFrame testId="login-page-root" title="ENGINEER LOGIN">
      <SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" withSignUp />
    </AuthFrame>
  );
}

export function SignUpPage() {
  return (
    <AuthFrame testId="register-page-root" title="CREATE YOUR ACCOUNT">
      <SignUp routing="path" path="/sign-up" signInUrl="/sign-in" />
    </AuthFrame>
  );
}
