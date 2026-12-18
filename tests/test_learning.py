"""Finite-difference check guards the hand-written neural backpropagation."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from models.train import forward,gradients,initialize
import numpy as np

class GradientTests(unittest.TestCase):
    def test_dense_relu_backprop(self):
        x=np.random.default_rng(42).normal(size=(5,6));y=np.array([[.2],[.4],[-.5],[1.2],[0.]])
        layers=initialize(np,17);_,analytic=gradients(np,layers,x,y,0)
        epsilon=1e-5
        for i,j,indices in [(0,0,(1,2)),(1,0,(2,1)),(2,0,(1,0)),(2,1,(0,))]:
            parameter=layers[i][j];original=parameter[indices]
            parameter[indices]=original+epsilon;plus=float(np.mean((forward(np,layers,x)[0]-y)**2))
            parameter[indices]=original-epsilon;minus=float(np.mean((forward(np,layers,x)[0]-y)**2))
            parameter[indices]=original
            self.assertAlmostEqual(float(analytic[i][j][indices]),(plus-minus)/(2*epsilon),places=6)

if __name__=='__main__':unittest.main(verbosity=2)
