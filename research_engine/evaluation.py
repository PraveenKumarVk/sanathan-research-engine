def packet(records, heldout):
    """Return the blind evaluation packet for the held-out record ids."""
    raise NotImplementedError("evaluation.packet is not implemented")


def score(records, heldout, ratings):
    """Return agreement and precision/recall counts for two reviewers' ratings."""
    raise NotImplementedError("evaluation.score is not implemented")
