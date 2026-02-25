"""
Query Processor Service Module.

Handles query expansion, domain detection, semantic enhancement,
flow-aware query expansion, and flow-type classification for cross-platform retrieval.
"""

import logging
import re
from typing import Dict, List, Set, Optional

logger = logging.getLogger(__name__)


# ===========================================================================
# Flow Type Definitions
# ===========================================================================
# Each flow type represents a distinct execution pattern in the codebase.

FLOW_TYPE_BRIDGE = "bridge"
FLOW_TYPE_BE_FIRST_NOTIFY = "be_first_notify"
FLOW_TYPE_DIRECT_SDK = "direct_sdk"
FLOW_TYPE_API_ONLY = "api_only"
FLOW_TYPE_NAVIGATION = "navigation_or_onehome"

# Keyword → flow type mapping for intent detection.
# Longer/more-specific keys checked first via sorted().
FLOW_TYPE_INTENT_MAP: Dict[str, str] = {
    # BE-first + notify patterns
    "đổi tên": FLOW_TYPE_BE_FIRST_NOTIFY,
    "rename": FLOW_TYPE_BE_FIRST_NOTIFY,
    "updateDeviceName": FLOW_TYPE_BE_FIRST_NOTIFY,
    "setDeviceName": FLOW_TYPE_BE_FIRST_NOTIFY,
    "device name": FLOW_TYPE_BE_FIRST_NOTIFY,
    "deviceNeedUpdate": FLOW_TYPE_BE_FIRST_NOTIFY,
    "updateDevicePartial": FLOW_TYPE_BE_FIRST_NOTIFY,
    "updateDeviceNative": FLOW_TYPE_BE_FIRST_NOTIFY,
    "update device": FLOW_TYPE_BE_FIRST_NOTIFY,
    "đổi tên camera": FLOW_TYPE_BE_FIRST_NOTIFY,
    "rename camera": FLOW_TYPE_BE_FIRST_NOTIFY,
    "rename device": FLOW_TYPE_BE_FIRST_NOTIFY,
    "tên thiết bị": FLOW_TYPE_BE_FIRST_NOTIFY,
    "setting camera": FLOW_TYPE_BE_FIRST_NOTIFY,
    "camera setting": FLOW_TYPE_BE_FIRST_NOTIFY,
    # Bridge patterns
    "setWifi": FLOW_TYPE_BRIDGE,
    "setWifiChange": FLOW_TYPE_BRIDGE,
    "wifi change": FLOW_TYPE_BRIDGE,
    "connectToWifi": FLOW_TYPE_BRIDGE,
    "formatSD": FLOW_TYPE_BRIDGE,
    "format sd": FLOW_TYPE_BRIDGE,
    "format thẻ nhớ": FLOW_TYPE_BRIDGE,
    "startRecord": FLOW_TYPE_BRIDGE,
    "stopRecord": FLOW_TYPE_BRIDGE,
    "ptz": FLOW_TYPE_BRIDGE,
    "preset": FLOW_TYPE_BRIDGE,
    "setPreset": FLOW_TYPE_BRIDGE,
    # Navigation / onehome patterns
    "onehome": FLOW_TYPE_NAVIGATION,
    "popToHome": FLOW_TYPE_NAVIGATION,
    "addCameraToPackage": FLOW_TYPE_NAVIGATION,
    "addPackage": FLOW_TYPE_NAVIGATION,
    "pushToPage": FLOW_TYPE_NAVIGATION,
    "pop về": FLOW_TYPE_NAVIGATION,
    "navigate": FLOW_TYPE_NAVIGATION,
    # API-only patterns
    "getDeviceList": FLOW_TYPE_API_ONLY,
    "device list": FLOW_TYPE_API_ONLY,
    "danh sách thiết bị": FLOW_TYPE_API_ONLY,
    "api call": FLOW_TYPE_API_ONLY,
}


# ===========================================================================
# Flow Layer Definitions
# ===========================================================================
# Each layer maps to file path patterns + targeted queries for gap-fill.

FLOW_KEYWORDS = [
    "luồng", "flow", "trace", "từ flutter đến native", "từ dart đến kotlin",
    "cross-platform", "cross platform", "end to end", "e2e",
    "từ ui đến sdk", "từ controller đến native", "full flow",
    "toàn bộ luồng", "explain the flow", "how does .* flow",
]

# Known features with their layer-specific queries.
# key = feature identifier, value = layer queries.
FEATURE_FLOW_MAP: Dict[str, Dict[str, List[str]]] = {
    "setWifiChange": {
        "controller": [
            "wifi_list_controller connectToWifi setWifiChange",
        ],
        "repository": [
            "camera_setting_repository setWifiChange",
        ],
        "flutter_plugin": [
            "oh_camera_sdk_method_channel SET_WIFI_CHANGE",
            "oh_camera_session setWifiChange",
        ],
        "native_plugin": [
            "OHCameraSdkPlugin SET_WIFI_CHANGE handleMethodCall",
        ],
        "native_tuya": [
            "OHTuyaCameraDevice setWifiChange wifi",
        ],
        "native_vnpt": [
            "OHVNPTCameraDevice setWifiChange wifi",
        ],
    },
    "setWifi": {
        "controller": [
            "wifi_list_controller connectToWifi setWifi",
        ],
        "repository": [
            "camera_setting_repository setWifi",
        ],
        "flutter_plugin": [
            "oh_camera_sdk_method_channel SET_WIFI",
            "oh_camera_session setWifi",
        ],
        "native_plugin": [
            "OHCameraSdkPlugin SET_WIFI handleMethodCall",
        ],
        "native_tuya": [
            "OHTuyaCameraDevice setWifi",
        ],
        "native_vnpt": [
            "OHVNPTCameraDevice setWifi",
        ],
    },
    # BE-first + notify features
    "setDeviceName": {
        "controller": [
            "setting_camera_controller setDeviceName",
        ],
        "repository": [
            "camera_setting_repository updateDeviceName",
            "camera_setting_repository updateDevicePartial",
        ],
        "service_api": [
            "OHCameraService updateDevicePartial",
        ],
        "notify_native": [
            "OHServiceCamera updateDeviceNative deviceNeedUpdate",
            "onehome_flutter deviceNeedUpdate",
        ],
    },
    "updateDeviceName": {
        "controller": [
            "setting_camera_controller setDeviceName updateDeviceName",
        ],
        "repository": [
            "camera_setting_repository updateDeviceName",
            "camera_setting_repository updateDevicePartial",
        ],
        "service_api": [
            "OHCameraService updateDevicePartial",
        ],
        "notify_native": [
            "OHServiceCamera updateDeviceNative deviceNeedUpdate",
            "onehome_flutter deviceNeedUpdate",
        ],
    },
}

# Feature → flow_type override (when feature is known to be a specific type)
FEATURE_FLOW_TYPE_MAP: Dict[str, str] = {
    "setWifiChange": FLOW_TYPE_BRIDGE,
    "setWifi": FLOW_TYPE_BRIDGE,
    "setDeviceName": FLOW_TYPE_BE_FIRST_NOTIFY,
    "updateDeviceName": FLOW_TYPE_BE_FIRST_NOTIFY,
}

# File patterns for each layer, keyed by flow_type then layer.
FLOW_LAYER_FILE_PATTERNS: Dict[str, List[str]] = {
    "controller": ["wifi_list_controller"],
    "repository": ["camera_setting_repository"],
    "flutter_plugin": ["oh_camera_sdk_method_channel", "oh_camera_session"],
    "native_plugin": ["OHCameraSdkPlugin"],
    "native_tuya": ["OHTuyaCameraDevice"],
    "native_vnpt": ["OHVNPTCameraDevice"],
}

# File patterns specific to BE-first + notify flows
FLOW_LAYER_FILE_PATTERNS_BE_FIRST: Dict[str, List[str]] = {
    "controller": ["setting_camera_controller"],
    "repository": ["camera_setting_repository"],
    "service_api": ["OHCameraService", "oh_camera_service"],
    "notify_native": ["OHServiceCamera", "oh_service_camera"],
}

# File patterns specific to navigation/onehome flows
FLOW_LAYER_FILE_PATTERNS_NAVIGATION: Dict[str, List[str]] = {
    "caller": ["controller"],
    "service": ["OHServiceCamera", "oh_service_camera"],
    "channel": ["onehome_flutter", "onehome"],
}


class QueryProcessor:
    """
    Process and expand user queries for better retrieval.

    Features:
    - Domain detection (WiFi, payment, session, etc.)
    - Query expansion with technical synonyms
    - Parameter extraction
    - Flow-aware query expansion for cross-platform tracing
    - Flow-type classification (bridge, be_first_notify, direct_sdk, etc.)
    """

    # Domain-specific keywords
    DOMAIN_KEYWORDS = {
        "wifi": ["wifi", "ssid", "password", "connect", "network", "keepconnect"],
        "payment": ["payment", "transaction", "checkout", "pay"],
        "camera": ["camera", "stream", "video", "capture"],
        "session": ["session", "destroy", "disconnect", "lifecycle"],
        "setting": ["setting", "cài đặt", "config", "configuration"],
    }

    # Technical synonyms for expansion
    TECHNICAL_SYNONYMS = {
        "keepconnect": ["keepCurrentConnection", "manual", "maintain connection"],
        "disconnect": ["ngắt kết nối", "terminate", "close connection"],
        "wifi": ["wireless", "network", "connectivity"],
    }

    # Bridge-related keywords
    BRIDGE_KEYWORDS = [
        "methodchannel", "invokemethod", "platform channel",
        "flutter to native", "dart to kotlin", "bridge"
    ]

    # Compiled regex for flow pattern detection (built once)
    _flow_pattern = re.compile(
        "|".join(re.escape(kw) for kw in FLOW_KEYWORDS),
        re.IGNORECASE,
    )

    def detect_domain(self, query: str) -> Set[str]:
        """
        Detect technical domains in the query.

        Args:
            query: User's query string

        Returns:
            Set of detected domains (e.g., {'wifi', 'camera'})
        """
        query_lower = query.lower()
        detected = set()

        for domain, keywords in self.DOMAIN_KEYWORDS.items():
            if any(kw in query_lower for kw in keywords):
                detected.add(domain)

        logger.debug("Detected domains: %s", detected)
        return detected

    def extract_parameters(self, query: str) -> List[str]:
        """
        Extract parameter names from query.

        Examples:
        - "keepConnect = false" -> ["keepConnect"]
        - "manual: Int" -> ["manual"]
        """
        # Pattern: word followed by = or :
        param_pattern = r'\b([a-zA-Z_][a-zA-Z0-9_]*)\s*[=:]'
        params = re.findall(param_pattern, query)

        logger.debug("Extracted parameters: %s", params)
        return params

    def is_flow_query(self, query: str) -> bool:
        """
        Detect if the query is asking about a cross-platform flow/trace.

        Args:
            query: User's query string.

        Returns:
            True if query matches flow/trace patterns.
        """
        return bool(self._flow_pattern.search(query))

    def detect_flow_type(self, query: str) -> Optional[str]:
        """
        Classify the flow type of a query based on intent keywords.

        Checks FLOW_TYPE_INTENT_MAP (longest match first) to determine
        whether the query describes a bridge, BE-first+notify, direct_sdk,
        api_only, or navigation flow.

        Args:
            query: User's query string.

        Returns:
            Flow type string (e.g. 'bridge', 'be_first_notify') or None.
        """
        query_lower = query.lower()

        # Check longest keywords first for specificity
        for keyword in sorted(FLOW_TYPE_INTENT_MAP.keys(), key=len, reverse=True):
            if keyword.lower() in query_lower:
                flow_type = FLOW_TYPE_INTENT_MAP[keyword]
                logger.info(
                    "Detected flow_type=%s from keyword '%s'",
                    flow_type, keyword,
                )
                return flow_type

        return None

    def detect_flow_feature(self, query: str) -> Optional[str]:
        """
        Extract the feature name from a flow query.

        Looks for known feature names (e.g. setWifiChange, setWifi) in the query.
        Also tries camelCase pattern extraction for unknown features.

        Args:
            query: User's query string.

        Returns:
            Feature name if found, None otherwise.
        """
        query_lower = query.lower()

        # Check known features first (longest match wins)
        for feature in sorted(FEATURE_FLOW_MAP.keys(), key=len, reverse=True):
            if feature.lower() in query_lower:
                logger.info("Detected known flow feature: %s", feature)
                return feature

        # Fallback: extract camelCase or PascalCase identifiers that look like methods
        method_pattern = r'\b((?:set|get|update|delete|create|connect|disconnect|format)[A-Z][a-zA-Z0-9]*)\b'
        match = re.search(method_pattern, query)
        if match:
            feature = match.group(1)
            logger.info("Detected flow feature via pattern: %s", feature)
            return feature

        return None

    def get_flow_layer_queries(
        self,
        feature: str,
        flow_type: Optional[str] = None,
    ) -> List[str]:
        """
        Generate layer-specific queries for a feature's cross-platform flow.

        For known features, returns pre-defined queries targeting each arch layer.
        For unknown features, generates queries based on flow_type.

        Args:
            feature: Feature/method name (e.g. 'setWifiChange').
            flow_type: Optional flow type to tailor query generation.

        Returns:
            List of targeted queries, one per architectural layer.
        """
        # Use pre-defined map if available
        if feature in FEATURE_FLOW_MAP:
            queries = []
            for layer_queries in FEATURE_FLOW_MAP[feature].values():
                queries.extend(layer_queries)
            logger.info(
                "Generated %d flow layer queries for known feature '%s'",
                len(queries), feature,
            )
            return queries

        # Generate queries based on flow_type for unknown features
        if flow_type == FLOW_TYPE_BE_FIRST_NOTIFY:
            queries = [
                f"setting_camera_controller {feature}",
                f"camera_setting_repository {feature}",
                f"OHCameraService {feature}",
                f"updateDevicePartial {feature}",
                f"OHServiceCamera {feature}",
                f"deviceNeedUpdate {feature}",
                f"onehome_flutter {feature}",
                f"updateDeviceNative {feature}",
            ]
        elif flow_type == FLOW_TYPE_NAVIGATION:
            queries = [
                f"OHServiceCamera {feature}",
                f"onehome_flutter {feature}",
                f"onehome {feature}",
            ]
        elif flow_type == FLOW_TYPE_API_ONLY:
            queries = [
                f"controller {feature}",
                f"repository {feature}",
                f"OHCameraService {feature}",
            ]
        else:
            # Default: bridge-style generic queries
            queries = [
                f"controller {feature}",
                f"repository {feature}",
                f"oh_camera_sdk_method_channel {feature}",
                f"oh_camera_session {feature}",
                f"OHCameraSdkPlugin {feature} handleMethodCall",
                f"OHTuyaCameraDevice {feature}",
                f"OHVNPTCameraDevice {feature}",
            ]

        logger.info(
            "Generated %d flow layer queries for feature '%s' (flow_type=%s)",
            len(queries), feature, flow_type,
        )
        return queries

    def get_flow_file_patterns(
        self,
        feature: str,
        flow_type: Optional[str] = None,
    ) -> Dict[str, List[str]]:
        """
        Get file path patterns that MUST be present in flow results.

        Returns patterns appropriate for the detected flow type:
        - bridge: controller, repository, plugin, native device
        - be_first_notify: controller, repository, API service, notify service
        - navigation: caller, service, channel

        Args:
            feature: Feature/method name.
            flow_type: Optional flow type to select correct pattern set.

        Returns:
            Dict mapping layer name -> list of file path substring patterns.
        """
        # Determine flow_type from feature if not provided
        if flow_type is None:
            flow_type = FEATURE_FLOW_TYPE_MAP.get(feature)

        if flow_type == FLOW_TYPE_BE_FIRST_NOTIFY:
            return FLOW_LAYER_FILE_PATTERNS_BE_FIRST.copy()
        elif flow_type == FLOW_TYPE_NAVIGATION:
            return FLOW_LAYER_FILE_PATTERNS_NAVIGATION.copy()
        else:
            # Default: bridge patterns
            return FLOW_LAYER_FILE_PATTERNS.copy()

    def expand_query(self, query: str, domains: Set[str]) -> List[str]:
        """
        Generate expanded queries based on detected domains.

        Args:
            query: Original query
            domains: Detected domains

        Returns:
            List of expanded query variations
        """
        expansions = [query]  # Always include original

        # Extract parameters
        params = self.extract_parameters(query)

        # Domain-specific expansions
        if "wifi" in domains:
            # Focus on WiFi configuration flow
            if params:
                expansions.append(f"setWifi {' '.join(params)} transformation")
                expansions.append(f"wifiChange {' '.join(params)} native")
            expansions.append("wifi configuration camera network")

        if "camera" in domains and "wifi" in domains:
            expansions.append("camera setWifi keepConnect manual parameter")

        # Flow-type-aware expansion for BE-first queries
        flow_type = self.detect_flow_type(query)
        if flow_type == FLOW_TYPE_BE_FIRST_NOTIFY:
            # Add BE-first specific expansions
            be_expansions = [
                "updateDeviceName",
                "updateDevicePartial",
                "setDeviceName",
                "deviceNeedUpdate",
                "onehome_flutter",
                "OHServiceCamera",
                "setting_camera_controller setDeviceName",
                "camera_setting_repository updateDeviceName",
            ]
            # Only add if not already present
            for exp in be_expansions:
                if exp.lower() not in query.lower():
                    expansions.append(exp)

        # Add technical synonyms
        for param in params:
            param_lower = param.lower()
            if param_lower in self.TECHNICAL_SYNONYMS:
                synonyms = self.TECHNICAL_SYNONYMS[param_lower]
                expansions.append(f"{param} {' '.join(synonyms)}")

        logger.info("Expanded query into %d variations", len(expansions))
        return expansions

    def should_filter_session_mgmt(self, query: str, domains: Set[str]) -> bool:
        """
        Determine if session management code should be filtered out.

        Returns True if query is about WiFi/config but NOT session lifecycle.
        """
        query_lower = query.lower()

        # If it's a WiFi query but doesn't mention session explicitly
        is_wifi_query = "wifi" in domains
        mentions_session = any(
            kw in query_lower
            for kw in ["session", "destroy", "lifecycle", "cleanup"]
        )

        should_filter = is_wifi_query and not mentions_session

        if should_filter:
            logger.info("Will filter out session management code")

        return should_filter


# Global instance
_query_processor: QueryProcessor = None


def get_query_processor() -> QueryProcessor:
    """Get global QueryProcessor instance."""
    global _query_processor
    if _query_processor is None:
        _query_processor = QueryProcessor()
    return _query_processor
