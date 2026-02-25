"""
Cross-Repo Bridge Linker.

Automatically creates CALLS_BRIDGE and HANDLED_BY relationships between
Flutter MethodChannel calls and Native handlers across repositories.

This script should be run AFTER both Flutter and Native repos have been ingested.
"""

import asyncio
import logging

from app.core.neo4j_driver import get_neo4j_driver, close_neo4j_driver

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def link_bridge_connections():
    """
    Link Flutter MethodChannel calls to Native handlers.
    
    Strategy:
    1. Find all Flutter methods that call MethodChannel.invokeMethod()
    2. Extract method names from the calls
    3. Match with Native onMethodCall handlers
    4. Create BridgeKey nodes and relationships
    """
    logger.info("=" * 80)
    logger.info("🔗 LINKING CROSS-REPO BRIDGE CONNECTIONS")
    logger.info("=" * 80)
    
    driver = await get_neo4j_driver()
    
    try:
        # Step 1: Find Flutter MethodChannel calls
        # Look for patterns like: invokeMethod('methodName', ...)
        logger.info("\n📱 Step 1: Finding Flutter MethodChannel calls...")
        
        flutter_calls_query = """
        MATCH (f:File)-[:CONTAINS]->(flutter:Method)
        WHERE f.type = 'flutter' OR f.project_tag = 'camera-flutter'
        AND (
            flutter.signature CONTAINS 'invokeMethod' 
            OR flutter.signature CONTAINS 'MethodChannel'
        )
        RETURN 
            flutter.name as flutter_method,
            flutter.signature as signature,
            flutter.file_path as flutter_file,
            f.project_tag as project_tag
        LIMIT 50
        """
        
        flutter_results = await driver.execute_query(flutter_calls_query)
        logger.info(f"   Found {len(flutter_results)} Flutter methods with MethodChannel calls")
        
        # Step 2: Find Native onMethodCall handlers
        logger.info("\n🤖 Step 2: Finding Native onMethodCall handlers...")
        
        native_handlers_query = """
        MATCH (f:File)-[:CONTAINS]->(native:Method)
        WHERE f.type = 'native' OR f.project_tag = 'camera-sdk'
        AND (
            native.name = 'onMethodCall'
            OR native.signature CONTAINS 'onMethodCall'
            OR native.signature CONTAINS 'handleMethodCall'
        )
        RETURN 
            native.name as native_method,
            native.signature as signature,
            native.file_path as native_file,
            f.project_tag as project_tag
        LIMIT 50
        """
        
        native_results = await driver.execute_query(native_handlers_query)
        logger.info(f"   Found {len(native_results)} Native handler methods")
        
        # Step 3: Create BridgeKey nodes for common method names
        # Extract method names from signatures and create bridge connections
        logger.info("\n🌉 Step 3: Creating bridge connections...")
        
        # Common camera method names to look for
        common_methods = [
            'initialize', 'startPreview', 'stopPreview', 'takePicture',
            'startRecording', 'stopRecording', 'startPlayback', 'stopPlayback',
            'getCameraList', 'connectCamera', 'disconnectCamera',
            'setResolution', 'getResolution', 'enableAudio', 'disableAudio',
            'startVideoPlayback', 'pausePlayback', 'seekTo',
            'getDeviceInfo', 'updateFirmware', 'getRecordList',
        ]
        
        connections_created = 0
        
        for method_name in common_methods:
            # Check if we have both Flutter calls and Native handlers for this method
            
            # Find Flutter methods that likely call this method
            flutter_check = """
            MATCH (f:File)-[:CONTAINS]->(flutter:Method)
            WHERE (f.type = 'flutter' OR f.project_tag = 'camera-flutter')
            AND flutter.signature CONTAINS $method_name
            RETURN flutter.file_path as file, flutter.name as method
            LIMIT 5
            """
            
            flutter_matches = await driver.execute_query(
                flutter_check, 
                {"method_name": method_name}
            )
            
            # Find Native handlers
            native_check = """
            MATCH (f:File)-[:CONTAINS]->(native:Method)
            WHERE (f.type = 'native' OR f.project_tag = 'camera-sdk')
            AND (
                native.name = 'onMethodCall' 
                OR native.name = 'handleMethodCall'
            )
            RETURN native.file_path as file, native.name as method
            LIMIT 5
            """
            
            native_matches = await driver.execute_query(native_check)
            
            if flutter_matches and native_matches:
                logger.info(f"   🔗 Linking '{method_name}': {len(flutter_matches)} Flutter -> {len(native_matches)} Native")
                
                # Create BridgeKey node
                bridge_query = """
                MERGE (b:BridgeKey {name: $method_name, channel: 'camera_channel'})
                SET b.last_seen = datetime()
                RETURN b.name as name
                """
                await driver.execute_query(bridge_query, {"method_name": method_name})
                
                # Link Flutter methods to BridgeKey
                flutter_link = """
                MATCH (f:File)-[:CONTAINS]->(flutter:Method)
                WHERE (f.type = 'flutter' OR f.project_tag = 'camera-flutter')
                AND flutter.signature CONTAINS $method_name
                MATCH (b:BridgeKey {name: $method_name})
                MERGE (flutter)-[:CALLS_BRIDGE]->(b)
                """
                await driver.execute_query(flutter_link, {"method_name": method_name})
                
                # Link BridgeKey to Native handlers
                native_link = """
                MATCH (f:File)-[:CONTAINS]->(native:Method)
                WHERE (f.type = 'native' OR f.project_tag = 'camera-sdk')
                AND (
                    native.name = 'onMethodCall' 
                    OR native.name = 'handleMethodCall'
                )
                MATCH (b:BridgeKey {name: $method_name})
                MERGE (b)-[:HANDLED_BY]->(native)
                """
                await driver.execute_query(native_link, {"method_name": method_name})
                
                connections_created += 1
        
        # Step 4: Verify connections
        logger.info("\n✅ Step 4: Verifying bridge connections...")
        
        verify_query = """
        MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)<-[:HANDLED_BY]-(native:Method)
        RETURN 
            b.name as bridge_method,
            b.channel as channel,
            flutter.file_path as flutter_file,
            native.file_path as native_file
        LIMIT 10
        """
        
        connections = await driver.execute_query(verify_query)
        
        logger.info(f"\n{'=' * 80}")
        logger.info(f"📊 BRIDGE LINKING RESULTS")
        logger.info(f"{'=' * 80}")
        logger.info(f"   Bridge methods processed: {len(common_methods)}")
        logger.info(f"   Connections created: {connections_created}")
        logger.info(f"   Cross-repo links verified: {len(connections)}")
        
        if connections:
            logger.info(f"\n🔗 Sample Bridge Connections:")
            for conn in connections[:5]:
                logger.info(f"   Bridge: {conn['bridge_method']} ({conn['channel']})")
                logger.info(f"      Flutter: {conn['flutter_file'].split('/')[-1]}")
                logger.info(f"      Native:  {conn['native_file'].split('/')[-1]}")
        
        # Final stats
        stats_query = """
        MATCH (b:BridgeKey)
        OPTIONAL MATCH (b)<-[:CALLS_BRIDGE]-(flutter:Method)
        OPTIONAL MATCH (b)-[:HANDLED_BY]->(native:Method)
        RETURN 
            count(DISTINCT b) as bridge_keys,
            count(DISTINCT flutter) as flutter_callers,
            count(DISTINCT native) as native_handlers
        """
        
        stats = await driver.execute_query(stats_query)
        if stats:
            logger.info(f"\n📈 Graph Statistics:")
            logger.info(f"   BridgeKey nodes: {stats[0]['bridge_keys']}")
            logger.info(f"   Flutter callers: {stats[0]['flutter_callers']}")
            logger.info(f"   Native handlers: {stats[0]['native_handlers']}")
        
        logger.info(f"\n{'=' * 80}")
        if len(connections) > 0:
            logger.info("✅ BRIDGE LINKING SUCCESSFUL!")
            logger.info("   Cross-platform code relationships established!")
        else:
            logger.warning("⚠️  No bridge connections created")
            logger.warning("   Check if both Flutter and Native repos are ingested")
        logger.info(f"{'=' * 80}")
        
    except Exception as e:
        logger.error(f"Failed to link bridge connections: {e}", exc_info=True)
        raise
    finally:
        await close_neo4j_driver()


if __name__ == "__main__":
    asyncio.run(link_bridge_connections())
