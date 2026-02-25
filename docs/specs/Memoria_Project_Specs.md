# **MEMORIA PROJECT TECHNICAL SPECIFICATIONS**

Version: 1.0.0  
Last Updated: 2025-12-17  
Classification: Internal Technical Documentation  
Status: Active

## **1\. PROJECT OVERVIEW & BUSINESS CONTEXT**

### **1.1. Identity & Definition**

* **Project Name:** Memoria (Second Brain).  
* **Application Type:** Cross-platform Mobile Application.  
* **Primary Goal:** Xây dựng bộ não thứ hai kỹ thuật số, hỗ trợ người dùng lưu trữ, xử lý và truy xuất thông tin cá nhân.

### **1.2. Core Philosophy (Non-negotiable)**

* **Privacy First:** Quyền riêng tư là ưu tiên tuyệt đối. Dữ liệu người dùng thuộc về người dùng.  
* **Edge Computing & Offline-First:** Mọi tác vụ xử lý dữ liệu nhạy cảm (AI Inference, Indexing, Processing) phải được thực hiện cục bộ trên thiết bị (On-device). Không gửi dữ liệu thô (Raw Data) lên Cloud.  
* **Repository Strategy:** Monorepo. Toàn bộ code (Client, Core, Tools) nằm trong một repository duy nhất để đảm bảo tính nhất quán về versioning và dependency.

## **2\. TECHNOLOGY STACK**

### **2.1. Presentation Layer (Mobile App)**

* **Framework:** Flutter.  
* **Role:** Chịu trách nhiệm hiển thị giao diện người dùng (UI), xử lý tương tác (Interaction), và gọi xuống Core Layer.  
* **Target Platforms:** iOS, Android.

### **2.2. Core Logic Layer ("The Brain")**

* **Language:** Rust.  
* **Package Name:** brain\_core.  
* **Role:** Đây là trái tim của hệ thống, chịu trách nhiệm cho các tác vụ nặng và yêu cầu bảo mật cao:  
  * Xử lý Audio (Processing, Analysis).  
  * AI Inference (On-device Models).  
  * Encryption/Decryption logic.  
  * Data persistence management.

### **2.3. Backend & Tooling Layer**

* **Language:** Go (Golang).  
* **Role (Phase 1):** Model Context Protocol (MCP) Server. Phục vụ việc kết nối context cho các công cụ AI.  
* **Role (Phase 2):** Microservices Backend (cho các tính năng Sync/Backup mã hóa \- nếu có).

## **3\. ENGINEERING STANDARDS & CRITICAL RULES**

### **3.1. Rust Engineering Standards (brain\_core)**

Các quy tắc này nhằm đảm bảo tính ổn định (Safety) và bảo mật (Security) của Core Layer.

* **Error Handling (Zero Panic Policy):**  
  * Tuyệt đối **KHÔNG** sử dụng .unwrap() hoặc .expect().  
  * Bắt buộc xử lý mọi khả năng lỗi bằng cơ chế Result\<T, E\> hoặc Option\<T\>.  
  * Hệ thống không được phép crash ở tầng Rust dưới bất kỳ tình huống nào.  
* **Data Security (Encryption At Rest):**  
  * Bắt buộc áp dụng mã hóa **AES-256** cho tất cả các file ghi âm (Audio files) hoặc dữ liệu nhạy cảm trước khi thực hiện thao tác ghi xuống đĩa (Disk I/O).  
* **FFI Communication (Foreign Function Interface):**  
  * Giao tiếp giữa Flutter và Rust phải hoàn toàn là **Asynchronous** (Bất đồng bộ).  
  * Không được phép chặn (Block) luồng gọi từ phía Flutter để đảm bảo trải nghiệm mượt mà.

### **3.2. Flutter Engineering Standards (UI/UX)**

Các quy tắc tối ưu hóa hiệu năng và kiến trúc cho Mobile App.

* **Performance Optimization:**  
  * **Main Thread Isolation:** Tuyệt đối không thực hiện các tác vụ nặng (Image compression, Encryption, Large JSON parsing) trên Main UI Thread.  
  * **Offloading:** Bắt buộc đẩy các tác vụ nặng xuống tầng Rust (brain\_core) hoặc sử dụng Dart Isolates nếu xử lý thuần Dart.  
* **State Management:**  
  * Pattern bắt buộc: **Bloc** hoặc **Cubit**.  
  * Mục tiêu: Tách biệt rõ ràng giữa Business Logic và UI Presentation, đảm bảo code dễ test và bảo trì.

## **4\. AI STRATEGY & DEV-OPS**

### **4.1. Context-Aware RAG Architecture**

Hệ thống RAG (Retrieval-Augmented Generation) hỗ trợ development được thiết kế để hiểu ngữ cảnh của mã nguồn đang được xử lý.

* **Routing Logic:**  
  * **IF** Input Context \== Rust Code (.rs) **THEN** Retrieve "Rust Rules & Safety Guidelines".  
  * **IF** Input Context \== Flutter Code (.dart) **THEN** Retrieve "UI Rules & State Management Patterns".  
* **Goal:** Giảm thiểu nhiễu thông tin (Noise) và tăng độ chính xác của gợi ý code.

### **4.2. CI/CD & AI Auditor**

* **Automated Review:** Tích hợp module "AI Auditor" vào quy trình CI/CD.  
* **Function:** Tự động quét và review code dựa trên các quy tắc đã định nghĩa ở mục 3 (Engineering Standards) trước khi Merge Request được chấp thuận.

### **4.3. Roadmap: Tooling Evolution**

* **Current State:** Module RAG đang chạy bằng Python.  
* **Future State:** Viết lại (Rewrite) module RAG thành **MCP Server** sử dụng **Go (Golang)**.  
* **Objective:** Tích hợp sâu vào IDE (như Cursor, VS Code) thông qua giao thức MCP, giúp Developer truy xuất Knowledge Base trực tiếp trong quá trình code.

## **5\. GLOSSARY & KEYWORDS (FOR VECTOR INDEXING)**

*Dùng để tối ưu hóa việc đánh trọng số từ khóa cho Vector Database.*

* **Keywords:** Memoria, Second Brain, Privacy First, Edge Computing, Offline-first, Monorepo, Flutter, Rust, brain\_core, Go, Golang, MCP, AES-256, Result/Option, Zero Panic, Async FFI, Isolates, Bloc, Cubit, Context-Aware RAG, AI Auditor.