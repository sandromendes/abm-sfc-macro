from __future__ import annotations

from typing import Tuple

try:
    import torch
    import torch.nn as nn

    class EconomicInformedMLP(nn.Module):
        def __init__(self, in_features: int, hidden_dim: int, out_features: int) -> None:
            super().__init__()
            self.net = nn.Sequential(
                nn.Linear(in_features, hidden_dim),
                nn.SiLU(),
                nn.Linear(hidden_dim, hidden_dim),
                nn.SiLU(),
                nn.Linear(hidden_dim, out_features),
            )

        def forward(self, x: "torch.Tensor") -> "torch.Tensor":
            return self.net(x)

    def accounting_informed_loss(
        pred: "torch.Tensor",
        target: "torch.Tensor",
        sfc_residual: "torch.Tensor",
        lambda_sfc: float = 1.0,
    ) -> Tuple["torch.Tensor", "torch.Tensor", "torch.Tensor"]:
        data_loss = nn.functional.mse_loss(pred, target)
        sfc_loss = torch.mean(sfc_residual ** 2)
        total_loss = data_loss + lambda_sfc * sfc_loss
        return total_loss, data_loss, sfc_loss

except ImportError:
    class EconomicInformedMLP:  # type: ignore[no-redef]
        def __init__(self, *args, **kwargs) -> None:
            raise RuntimeError("PyTorch não instalado. Instale com: pip install 'abm-sfc-macro[ml]'")

    def accounting_informed_loss(*args, **kwargs):  # type: ignore[no-redef]
        raise RuntimeError("PyTorch não instalado. Instale com: pip install 'abm-sfc-macro[ml]'")
