import React, { useState } from 'react';
import { Eye, EyeOff, X } from 'lucide-react';
import type { UserAccount } from '../types';

type AuthTab = 'login' | 'signup' | 'reset';

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: (user: UserAccount, token: string) => void;
}

export const AuthModal: React.FC<AuthModalProps> = ({ open, onClose, onAuthenticated }) => {
  const [tab, setTab] = useState<AuthTab>('login');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [showSignupJump, setShowSignupJump] = useState(false);
  const [notice, setNotice] = useState('');

  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [rememberLogin, setRememberLogin] = useState(true);
  const [showLoginPass, setShowLoginPass] = useState(false);

  const [signupName, setSignupName] = useState('');
  const [signupEmail, setSignupEmail] = useState('');
  const [signupPassword, setSignupPassword] = useState('');
  const [signupPin, setSignupPin] = useState('');
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [rememberSignup, setRememberSignup] = useState(true);
  const [showSignupPass, setShowSignupPass] = useState(false);

  const [resetEmail, setResetEmail] = useState('');
  const [resetPin, setResetPin] = useState('');
  const [resetNewPass, setResetNewPass] = useState('');
  const [showResetPass, setShowResetPass] = useState(false);

  if (!open) return null;

  const switchTab = (next: AuthTab) => {
    setTab(next);
    setError('');
    setNotice('');
    setShowSignupJump(false);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setNotice('');
    setShowSignupJump(false);
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: loginEmail,
          password: loginPassword,
          remember_me: rememberLogin,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'Could not sign in.');
        if (data.code === 'ACCOUNT_NOT_FOUND' || /no account found/i.test(data.error || '')) {
          setShowSignupJump(true);
        }
        return;
      }
      onAuthenticated(data.user, data.token);
      onClose();
    } catch {
      setError('Network error while signing in. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleSignup = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setNotice('');
    try {
      const res = await fetch('/api/auth/signup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          display_name: signupName,
          email: signupEmail,
          password: signupPassword,
          recovery_pin: signupPin,
          accept_terms: acceptTerms,
          remember_me: rememberSignup,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'Could not create account.');
        return;
      }
      onAuthenticated(data.user, data.token);
      onClose();
    } catch {
      setError('Network error while creating account.');
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setNotice('');
    try {
      const res = await fetch('/api/auth/reset-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: resetEmail,
          recovery_pin: resetPin,
          new_password: resetNewPass,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'Could not reset password.');
        return;
      }
      setNotice(data.message || 'Password updated. You can now log in.');
      setLoginEmail(resetEmail);
      setTimeout(() => switchTab('login'), 900);
    } catch {
      setError('Network error while resetting password.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="authModalHeading"
    >
      <div className="w-full sm:max-w-md bg-white rounded-t-3xl sm:rounded-2xl border border-slate-200 shadow-xl p-5 sm:p-6 max-h-[92vh] overflow-y-auto">
        <div className="flex items-start justify-between gap-4 mb-4">
          <div>
            <h2 id="authModalHeading" className="text-lg font-semibold text-slate-900">
              {tab === 'login' ? 'Welcome back' : tab === 'signup' ? 'Create your account' : 'Reset your password'}
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Sign in with email to keep your chats, practice accuracy, and mock exams synced across mobile and desktop.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close sign in dialog"
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-xl text-slate-500 hover:text-slate-900 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="grid grid-cols-3 gap-1 p-1 bg-slate-100 rounded-xl mb-4">
          {([
            ['login', 'Log in'],
            ['signup', 'Sign up'],
            ['reset', 'Reset PIN'],
          ] as Array<[AuthTab, string]>).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => switchTab(id)}
              className={`min-h-[40px] rounded-lg text-xs font-semibold transition-colors whitespace-nowrap ${
                tab === id ? 'bg-white text-blue-600 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 space-y-2">
            <p>{error}</p>
            {showSignupJump && (
              <button
                type="button"
                onClick={() => {
                  setSignupEmail(loginEmail.trim());
                  switchTab('signup');
                }}
                className="min-h-[40px] px-3 py-1.5 rounded-lg bg-blue-600 text-white font-semibold hover:bg-blue-700"
              >
                Sign up with this email
              </button>
            )}
          </div>
        )}

        {notice && (
          <div className="mb-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
            {notice}
          </div>
        )}

        {tab === 'login' && (
          <form onSubmit={handleLogin} className="space-y-3.5">
            <div>
              <label htmlFor="loginEmail" className="block text-xs font-medium text-slate-700 mb-1">
                Email address
              </label>
              <input
                id="loginEmail"
                type="email"
                required
                autoComplete="email"
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full min-h-[44px] px-3.5 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label htmlFor="loginPassword" className="block text-xs font-medium text-slate-700 mb-1">
                Password
              </label>
              <div className="relative flex items-center">
                <input
                  id="loginPassword"
                  type={showLoginPass ? 'text' : 'password'}
                  required
                  autoComplete="current-password"
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full min-h-[44px] pl-3.5 pr-12 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <button
                  type="button"
                  onClick={() => setShowLoginPass((v) => !v)}
                  aria-label={showLoginPass ? 'Hide password' : 'Show password'}
                  className="absolute right-1 min-h-[40px] min-w-[40px] inline-flex items-center justify-center text-slate-500 hover:text-slate-900"
                >
                  {showLoginPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs">
              <label className="inline-flex items-center gap-2 text-slate-600 cursor-pointer min-h-[40px]">
                <input
                  type="checkbox"
                  checked={rememberLogin}
                  onChange={(e) => setRememberLogin(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600"
                />
                <span>Keep me signed in (30 days)</span>
              </label>
              <button
                type="button"
                onClick={() => {
                  setResetEmail(loginEmail);
                  switchTab('reset');
                }}
                className="text-blue-600 font-medium hover:underline min-h-[40px]"
              >
                Forgot password?
              </button>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full min-h-[46px] rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-60 transition-colors"
            >
              {loading ? 'Signing in...' : 'Log in'}
            </button>

            <p className="text-center text-xs text-slate-500 pt-1">
              First time here?{' '}
              <button
                type="button"
                onClick={() => {
                  setSignupEmail(loginEmail);
                  switchTab('signup');
                }}
                className="text-blue-600 font-semibold hover:underline"
              >
                Create an account via Sign up
              </button>
            </p>
          </form>
        )}

        {tab === 'signup' && (
          <form onSubmit={handleSignup} className="space-y-3">
            <div>
              <label htmlFor="signupName" className="block text-xs font-medium text-slate-700 mb-1">
                Full name
              </label>
              <input
                id="signupName"
                type="text"
                required
                value={signupName}
                onChange={(e) => setSignupName(e.target.value)}
                placeholder="Your name"
                className="w-full min-h-[44px] px-3.5 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label htmlFor="signupEmail" className="block text-xs font-medium text-slate-700 mb-1">
                Email address
              </label>
              <input
                id="signupEmail"
                type="email"
                required
                autoComplete="email"
                value={signupEmail}
                onChange={(e) => setSignupEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full min-h-[44px] px-3.5 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="signupPass" className="block text-xs font-medium text-slate-700 mb-1">
                  Password (8+ chars)
                </label>
                <div className="relative flex items-center">
                  <input
                    id="signupPass"
                    type={showSignupPass ? 'text' : 'password'}
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={signupPassword}
                    onChange={(e) => setSignupPassword(e.target.value)}
                    placeholder="Min 8 characters"
                    className="w-full min-h-[44px] pl-3.5 pr-11 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <button
                    type="button"
                    onClick={() => setShowSignupPass((v) => !v)}
                    aria-label={showSignupPass ? 'Hide password' : 'Show password'}
                    className="absolute right-1 min-h-[40px] min-w-[40px] inline-flex items-center justify-center text-slate-500"
                  >
                    {showSignupPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <div>
                <label htmlFor="signupPin" className="block text-xs font-medium text-slate-700 mb-1">
                  Recovery PIN (4-6 digits)
                </label>
                <input
                  id="signupPin"
                  type="text"
                  inputMode="numeric"
                  pattern="\d{4,6}"
                  maxLength={6}
                  required
                  value={signupPin}
                  onChange={(e) => setSignupPin(e.target.value)}
                  placeholder="e.g. 4829"
                  className="w-full min-h-[44px] px-3.5 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs text-slate-600">
              <div className="font-semibold text-slate-800">Account Formalities &amp; Study Policy</div>
              <label className="flex items-start gap-2.5 cursor-pointer leading-relaxed">
                <input
                  type="checkbox"
                  required
                  checked={acceptTerms}
                  onChange={(e) => setAcceptTerms(e.target.checked)}
                  className="mt-0.5 rounded border-slate-300 text-blue-600"
                />
                <span>
                  I accept the Terms of Service, Privacy Notice (my progress &amp; chats belong only to my account), and the Academic Honor Code (no uploading confidential exam papers).
                </span>
              </label>
              <label className="flex items-center gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={rememberSignup}
                  onChange={(e) => setRememberSignup(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600"
                />
                <span>Keep me signed in on this device for 30 days</span>
              </label>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full min-h-[46px] rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-60 transition-colors"
            >
              {loading ? 'Creating account...' : 'Create account'}
            </button>
          </form>
        )}

        {tab === 'reset' && (
          <form onSubmit={handleReset} className="space-y-3.5">
            <div>
              <label htmlFor="resetEmail" className="block text-xs font-medium text-slate-700 mb-1">
                Account email
              </label>
              <input
                id="resetEmail"
                type="email"
                required
                value={resetEmail}
                onChange={(e) => setResetEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full min-h-[44px] px-3.5 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label htmlFor="resetPin" className="block text-xs font-medium text-slate-700 mb-1">
                Recovery PIN
              </label>
              <input
                id="resetPin"
                type="text"
                inputMode="numeric"
                required
                value={resetPin}
                onChange={(e) => setResetPin(e.target.value)}
                placeholder="4-6 digit PIN chosen at sign up"
                className="w-full min-h-[44px] px-3.5 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label htmlFor="resetPass" className="block text-xs font-medium text-slate-700 mb-1">
                New password (min 8 chars)
              </label>
              <div className="relative flex items-center">
                <input
                  id="resetPass"
                  type={showResetPass ? 'text' : 'password'}
                  required
                  minLength={8}
                  value={resetNewPass}
                  onChange={(e) => setResetNewPass(e.target.value)}
                  placeholder="Enter new password"
                  className="w-full min-h-[44px] pl-3.5 pr-12 py-2 rounded-xl border border-slate-200 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <button
                  type="button"
                  onClick={() => setShowResetPass((v) => !v)}
                  aria-label={showResetPass ? 'Hide password' : 'Show password'}
                  className="absolute right-1 min-h-[40px] min-w-[40px] inline-flex items-center justify-center text-slate-500"
                >
                  {showResetPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full min-h-[46px] rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-60 transition-colors"
            >
              {loading ? 'Updating...' : 'Update password'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};
