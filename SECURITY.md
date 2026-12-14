# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| latest  | :white_check_mark: |
| older   | :x:                |

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report them via email to: rfsbraz@proton.me

When reporting a vulnerability, please include:

- Type of vulnerability (e.g., authentication bypass, injection, information disclosure)
- Full paths of source file(s) related to the vulnerability
- Step-by-step instructions to reproduce the issue
- Proof-of-concept or exploit code (if possible)
- Potential impact of the vulnerability

## What to Expect

- **Initial Response**: We will acknowledge receipt of your vulnerability report within 48 hours.
- **Status Updates**: We will provide updates on the progress of addressing the vulnerability at least every 7 days.
- **Resolution**: Once the vulnerability is confirmed, we will work on a fix and coordinate disclosure with you.

## Security Best Practices for Users

1. **Change the default login**: PlexyTrack ships with `admin` / `admin` and forces a password change on first sign-in. Do that before exposing it to the internet.
2. **Protect your tokens**: Plex, Trakt and Simkl tokens are stored in the config and state folders. Keep them readable only by you.
3. **Use a reverse proxy with HTTPS** if you expose PlexyTrack outside your network.
4. **Keep updated**: Use the latest release to get the most recent security fixes.

## Scope

This security policy applies to the PlexyTrack fork maintained at https://github.com/rfsbraz/plexytrack.

Third-party dependencies have their own security policies. Please report vulnerabilities in dependencies to their respective maintainers.
