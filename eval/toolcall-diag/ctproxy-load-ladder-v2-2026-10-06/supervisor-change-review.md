# CT-PROXY v2 supervisor change review

The only changed guarded artifact is the supervisor. The previous source was reconstructed from the current source by reversing the priority move, and its complete SHA-256 matches the original frozen fingerprint exactly. Both sources and the unified diff are retained.

The change moves explicit offload-incompatibility classification ahead of the operational crawl classification. The draft correction was made while preflight was running. The post-admission guard caught the source/fingerprint mismatch; no GPU rung launched, and no fingerprint history was reset. All other guarded artifacts matched.

Next-run preparation must finish every script edit before collecting the immutable snapshot. This review does not authorize another GPU attempt.
