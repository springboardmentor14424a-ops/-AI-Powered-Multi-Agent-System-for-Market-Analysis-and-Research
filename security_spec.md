# StockPilot Security Specification (Firestore Rules TDD)

## 1. Data Invariants
1. **Strict Ownership**: Every document in `/users/{userId}`, `/watchlist/{itemId}`, `/researchTasks/{taskId}`, `/researchTasks/{taskId}/agentResults/{agentName}`, `/researchTasks/{taskId}/reports/{reportId}`, and `/importedDatasets/{datasetId}` belongs strictly to the authenticated verified user (`request.auth.uid`). Cross-user reads, queries, updates, or deletes are denied.
2. **Master Gate on Subcollections**: Access to `agentResults` and `reports` requires reading the parent `/researchTasks/{taskId}` document via `get()` and verifying `userId == request.auth.uid`.
3. **Immutable Audit & Report Records**: Completed/partial/failed/cancelled `researchTasks`, `agentResults`, and `reports` cannot be silently mutated or rewritten after terminal state; new analyses create a new task.
4. **Verified Email & Identity Integrity**: All authenticated writes require `request.auth != null && request.auth.token.email_verified == true` and incoming `uid`/`userId` must equal `request.auth.uid`.
5. **Temporal Integrity & Bounded Payloads**: `createdAt` and `updatedAt` must match `request.time`; all string and array fields enforce strict `.size()` bounds.

## 2. The "Dirty Dozen" Adversarial Payloads (Must All Return PERMISSION_DENIED)
1. **Unauthenticated read on `/users/{uid}`**: `auth = null` -> DENIED.
2. **Cross-user read on `/researchTasks/{otherTaskId}`**: `auth.uid = 'userB'` reading `userId = 'userA'` -> DENIED.
3. **Blanket list query without owner filter on `/watchlist`**: `list` without matching `resource.data.userId == request.auth.uid` -> DENIED.
4. **Shadow field injection on `/users/{uid}`**: `create` with extra field `isAdmin: true` -> DENIED (`keys().hasOnly(...)`).
5. **Identity spoofing on `/watchlist/{itemId}`**: `userA` creating with `userId: 'userB'` -> DENIED.
6. **Unverified email spoofing**: `auth.token.email_verified == false` -> DENIED.
7. **ID poisoning**: Document ID exceeding 128 chars or containing invalid characters (`../admin`) -> DENIED (`isValidId`).
8. **Backdated timestamp**: `createdAt` set to client date instead of `request.time` -> DENIED.
9. **Immutable field mutation**: Updating `createdAt` or `uid` on `/users/{uid}` -> DENIED.
10. **Terminal state tampering**: Updating a `researchTasks/{taskId}` document whose existing `status` is `completed` -> DENIED.
11. **Report overwrite**: Updating an existing immutable `reports/{reportId}` document -> DENIED.
12. **Orphaned agentResult write**: Creating `agentResults/fundamental` under a `taskId` owned by another user -> DENIED (Master Gate `get()`).
