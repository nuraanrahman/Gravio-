# Multi-Tenant Architecture and JWT Authentication

A multi-tenant application serves multiple independent customers, called
tenants, from one shared deployment, while keeping each tenant's data
completely invisible to every other tenant. There are several ways to achieve
this isolation. At one extreme, each tenant could get its own database, which
gives the strongest isolation guarantees but is expensive to operate at scale.
At the other extreme — the approach this platform uses — every tenant's rows
live in the same shared tables, and every single query is filtered by a
`tenant_id` column. This row-filtering approach is far cheaper to run and
simpler to operate, and it is safe as long as the `tenant_id` filter is applied
absolutely everywhere data is read or written, with no exceptions.

To make that "everywhere, no exceptions" guarantee enforceable rather than just
hoped-for, the system funnels every authenticated request through a single
dependency function that resolves the caller's identity. That function decodes
the caller's JSON Web Token (JWT), looks up the corresponding user record by
matching both the user's email and their tenant id, and hands the rest of the
request handler a user object that already carries the correct `tenant_id`.
Because every router and service downstream receives the tenant id from this
one chokepoint rather than from a client-supplied parameter, there is no way
for a request to "claim" a different tenant than the one its token actually
belongs to — the isolation guarantee is structural, not just a convention that
individual endpoints have to remember to follow.

A JWT used this way carries at least two claims in its payload: `sub`, the
standard claim identifying the subject of the token (here, the user's email
address), and a custom `tenant_id` claim identifying which tenant the user
belongs to. The token is signed with a server-side secret using a symmetric
algorithm such as HS256, so the server can verify that the claims have not been
tampered with after the token was issued, without needing to look anything up
for the verification step itself — only for the subsequent database lookup that
confirms the user and tenant still exist and are linked.

Registration in such a system typically supports two paths from one form: if
the chosen tenant slug — a short, URL-safe identifier like "acme" — does not yet
exist, a brand-new tenant is created and the registering user becomes its first
member with administrative privileges; if the slug already exists, the new user
simply joins that existing tenant as a regular member. This lets a single
sign-up flow serve both "start a new workspace" and "join my team's existing
workspace" without separate user interfaces.
