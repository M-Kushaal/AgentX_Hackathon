"""AgentX submission entry: adaptive Seller, plus explicitly named alternatives."""
from agentx.settlement import Seller, StrictTerminalSeller, CompetitiveSeller
NormalSeller = Seller
from agentx.adaptive import ResearchSeller
from agentx.llm_seller import Seller as LLMSeller
from agentx.official import Seller as LegacyStrictSeller,ForecastSeller
