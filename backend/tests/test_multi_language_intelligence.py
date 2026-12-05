import uuid
import pytest
from sqlalchemy.orm import Session

from app.core.database import Base, SessionLocal, engine
from app.ingestion.chunker import chunk_parsed_file
from app.ingestion.language_detector import detect_language
from app.ingestion.parser import parse_source_file, serialize_symbols
from app.ingestion.symbol_resolver import symbol_resolver
from app.ingestion.tree_sitter_engine import tree_sitter_engine
from app.ingestion.indexer import repository_indexer
from app.models.repository import IndexingJob, Repository
from app.rag.flow_analysis import extract_function_flow
from app.rag.retriever import retriever


def test_tree_sitter_python_extraction():
    code = '''import sys
from fastapi import APIRouter

router = APIRouter()

class BaseService:
    """Base class for services."""
    pass

@router.get("/api/users")
class UserService(BaseService):
    @classmethod
    def list_users(cls, limit: int = 10):
        """List active users."""
        validate_limit(limit)
        return cls.fetch_all()

def validate_limit(n: int):
    if n <= 0:
        raise ValueError("Invalid limit")
'''
    parsed = tree_sitter_engine.parse_file("services/user.py", "Python", code)
    assert parsed.parser_engine.startswith("tree-sitter")
    assert "sys" in parsed.imports or "fastapi" in parsed.imports

    sym_dict = {s.name: s for s in parsed.symbols}
    assert "BaseService" in sym_dict
    assert sym_dict["BaseService"].symbol_type == "class"

    assert "UserService" in sym_dict
    assert "BaseService" in sym_dict["UserService"].inheritance
    assert any("@router.get" in d for d in sym_dict["UserService"].decorators)

    assert "UserService.list_users" in sym_dict
    method = sym_dict["UserService.list_users"]
    assert method.symbol_type == "method"
    assert method.parent == "UserService"
    calls = [c["target_name"] for c in method.calls]
    assert any("validate_limit" in c for c in calls)

    assert "validate_limit" in sym_dict
    assert sym_dict["validate_limit"].symbol_type == "function"


def test_tree_sitter_typescript_and_javascript_extraction():
    ts_code = '''import { Request, Response } from 'express';
import { BaseService } from './base.service';

export interface UserDTO {
    id: string;
    name: string;
}

export enum Role {
    ADMIN = 'ADMIN',
    USER = 'USER',
}

@Controller('/api/users')
export class UserService extends BaseService implements UserDTO {
    @Get('/:id')
    async getUser(id: string): Promise<UserDTO> {
        this.validate(id);
        return await this.repo.find(id);
    }
}

export const createHandler = (req: Request, res: Response) => {
    const s = new UserService();
    s.getUser(req.params.id);
};
'''
    parsed = tree_sitter_engine.parse_file("src/user.service.ts", "TypeScript", ts_code)
    assert parsed.parser_engine.startswith("tree-sitter")
    assert "express" in parsed.imports or "./base.service" in parsed.imports

    sym_dict = {s.name: s for s in parsed.symbols}
    assert "UserDTO" in sym_dict
    assert sym_dict["UserDTO"].symbol_type == "interface"
    assert sym_dict["UserDTO"].is_exported is True

    assert "Role" in sym_dict
    assert sym_dict["Role"].symbol_type == "enum"
    assert sym_dict["Role"].is_exported is True

    assert "UserService" in sym_dict
    svc = sym_dict["UserService"]
    assert svc.symbol_type == "class"
    assert "BaseService" in svc.inheritance or "UserDTO" in svc.inheritance
    assert any("Controller" in d for d in svc.decorators)

    assert "UserService.getUser" in sym_dict
    get_user = sym_dict["UserService.getUser"]
    assert get_user.symbol_type == "method"
    assert get_user.parent == "UserService"
    assert get_user.api_route is not None
    assert get_user.api_route["method"] == "GET"
    assert get_user.api_route["path"] == "/:id"

    calls = [c["target_name"] for c in get_user.calls]
    assert any("this.validate" in c for c in calls)
    assert any("this.repo.find" in c for c in calls)

    assert "createHandler" in sym_dict
    assert sym_dict["createHandler"].is_exported is True


def test_tree_sitter_java_extraction():
    java_code = '''package com.example.service;

import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class UserController extends BaseController implements UserService {
    @Override
    @GetMapping("/api/users")
    public List<User> getAllUsers() {
        this.logger.info("Fetching users");
        return this.repository.findAll();
    }
}
'''
    parsed = tree_sitter_engine.parse_file("src/main/java/com/example/UserController.java", "Java", java_code)
    assert parsed.parser_engine.startswith("tree-sitter")
    assert any("org.springframework" in imp for imp in parsed.imports)

    sym_dict = {s.name: s for s in parsed.symbols}
    assert "UserController" in sym_dict
    ctrl = sym_dict["UserController"]
    assert ctrl.symbol_type == "class"
    assert "BaseController" in ctrl.inheritance or "UserService" in ctrl.inheritance
    assert any("RestController" in d for d in ctrl.decorators)
    assert ctrl.is_exported is True

    assert "UserController.getAllUsers" in sym_dict
    m = sym_dict["UserController.getAllUsers"]
    assert m.symbol_type == "method"
    assert m.api_route is not None
    assert m.api_route["method"] == "GET"
    assert m.api_route["path"] == "/api/users"
    calls = [c["target_name"] for c in m.calls]
    assert any("this.logger.info" in c for c in calls)
    assert any("this.repository.findAll" in c for c in calls)


def test_tree_sitter_go_extraction():
    go_code = '''package service

import (
    "fmt"
    "net/http"
)

type User struct {
    ID string
    Name string
}

type UserFinder interface {
    FindUser(id string) (*User, error)
}

func (u *User) GetDisplayName() string {
    return fmt.Sprintf("User: %s", u.Name)
}

func HandleUser(w http.ResponseWriter, r *http.Request) {
    u := &User{Name: "Alice"}
    fmt.Println(u.GetDisplayName())
}
'''
    parsed = tree_sitter_engine.parse_file("service/user.go", "Go", go_code)
    assert parsed.parser_engine.startswith("tree-sitter")
    assert any("fmt" in imp for imp in parsed.imports)

    sym_dict = {s.name: s for s in parsed.symbols}
    assert "User" in sym_dict
    assert sym_dict["User"].symbol_type == "struct"
    assert sym_dict["User"].is_exported is True

    assert "UserFinder" in sym_dict
    assert sym_dict["UserFinder"].symbol_type == "interface"
    assert sym_dict["UserFinder"].is_exported is True

    assert "User.GetDisplayName" in sym_dict
    m = sym_dict["User.GetDisplayName"]
    assert m.symbol_type == "method"
    assert m.parent == "User"
    assert m.is_exported is True

    assert "HandleUser" in sym_dict
    fn = sym_dict["HandleUser"]
    assert fn.symbol_type == "function"
    assert fn.is_exported is True
    calls = [c["target_name"] for c in fn.calls]
    assert any("fmt.Println" in c or "GetDisplayName" in c for c in calls)


def test_tree_sitter_rust_extraction():
    rust_code = '''use std::collections::HashMap;

#[derive(Debug, Clone)]
pub struct AppConfig {
    pub port: u16,
}

pub trait Runner {
    fn run(&self);
}

pub enum ServerState {
    Starting,
    Running,
}

impl Runner for AppConfig {
    fn run(&self) {
        self.log_start();
        println!("Server running on port {}", self.port);
    }
}

#[get("/health")]
pub fn health_check() -> &'static str {
    "OK"
}
'''
    parsed = tree_sitter_engine.parse_file("src/config.rs", "Rust", rust_code)
    assert parsed.parser_engine.startswith("tree-sitter")
    assert any("std::collections" in imp for imp in parsed.imports)

    sym_dict = {s.name: s for s in parsed.symbols}
    assert "AppConfig" in sym_dict
    assert sym_dict["AppConfig"].symbol_type == "struct"
    assert sym_dict["AppConfig"].is_exported is True

    assert "Runner" in sym_dict
    assert sym_dict["Runner"].symbol_type == "trait"
    assert sym_dict["Runner"].is_exported is True

    assert "ServerState" in sym_dict
    assert sym_dict["ServerState"].symbol_type == "enum"

    assert "AppConfig.run" in sym_dict
    m = sym_dict["AppConfig.run"]
    assert m.symbol_type == "method"
    assert m.parent == "AppConfig"
    assert "Runner" in m.inheritance

    assert "health_check" in sym_dict
    hc = sym_dict["health_check"]
    assert hc.api_route is not None
    assert hc.api_route["method"] == "GET"
    assert hc.api_route["path"] == "/health"


def test_tree_sitter_c_and_cpp_extraction():
    c_code = '''#include <stdio.h>

struct Vector2D {
    float x;
    float y;
};

enum Status {
    STATUS_OK = 0,
    STATUS_ERROR = 1
};

void normalize(struct Vector2D* vec) {
    float len = calculate_length(vec);
    vec->x /= len;
}
'''
    c_parsed = tree_sitter_engine.parse_file("math/vector.c", "C", c_code)
    assert c_parsed.parser_engine.startswith("tree-sitter")
    assert "stdio.h" in c_parsed.imports

    c_syms = {s.name: s for s in c_parsed.symbols}
    assert "Vector2D" in c_syms
    assert c_syms["Vector2D"].symbol_type == "struct"
    assert "Status" in c_syms
    assert c_syms["Status"].symbol_type == "enum"
    assert "normalize" in c_syms
    assert c_syms["normalize"].symbol_type == "function"

    cpp_code = '''#include <iostream>
#include <vector>

namespace Engine {
    class MeshRenderer : public Component {
    public:
        virtual void Render() {
            this->PrepareShaders();
            DrawMesh();
        }
    };
}
'''
    cpp_parsed = tree_sitter_engine.parse_file("engine/renderer.cpp", "C++", cpp_code)
    assert cpp_parsed.parser_engine.startswith("tree-sitter")
    assert "iostream" in cpp_parsed.imports
    cpp_syms = {s.name: s for s in cpp_parsed.symbols}
    assert "MeshRenderer" in cpp_syms
    assert cpp_syms["MeshRenderer"].symbol_type == "class"
    assert "Component" in cpp_syms["MeshRenderer"].inheritance


def test_tree_sitter_ruby_extraction():
    ruby_code = '''require 'json'

module Services
  class PaymentGateway < BaseGateway
    def process_charge(amount)
      validate_amount(amount)
      self.send_transaction(amount)
    end
  end
end
'''
    parsed = tree_sitter_engine.parse_file("app/services/payment.rb", "Ruby", ruby_code)
    assert parsed.parser_engine.startswith("tree-sitter")
    assert "json" in parsed.imports

    sym_dict = {s.name: s for s in parsed.symbols}
    assert any("PaymentGateway" in name for name in sym_dict)
    gateway_key = next(k for k in sym_dict if "PaymentGateway" in k and sym_dict[k].symbol_type == "class")
    gateway = sym_dict[gateway_key]
    assert "BaseGateway" in gateway.inheritance

    method_key = next(k for k in sym_dict if "process_charge" in k)
    method = sym_dict[method_key]
    assert method.symbol_type == "method"
    calls = [c["target_name"] for c in method.calls]
    assert any("validate_amount" in c or "send_transaction" in c for c in calls)


def test_tree_sitter_php_extraction():
    php_code = '''<?php
namespace App\\Services;

use App\\Models\\User;

interface PaymentInterface {
    public function pay($amount);
}

class CheckoutService extends BaseService implements PaymentInterface {
    public function pay($amount) {
        $this->verifyAccount();
        return $this->gateway->charge($amount);
    }
}
'''
    parsed = tree_sitter_engine.parse_file("src/Services/CheckoutService.php", "PHP", php_code)
    assert parsed.parser_engine.startswith("tree-sitter")
    assert any("App\\Models\\User" in imp for imp in parsed.imports)

    sym_dict = {s.name: s for s in parsed.symbols}
    intf_key = next(k for k in sym_dict if "PaymentInterface" in k)
    assert sym_dict[intf_key].symbol_type == "interface"

    svc_key = next(k for k in sym_dict if "CheckoutService" in k and sym_dict[k].symbol_type == "class")
    svc = sym_dict[svc_key]
    assert "BaseService" in svc.inheritance or "PaymentInterface" in svc.inheritance

    pay_key = next(k for k in sym_dict if "CheckoutService" in k and "pay" in k and sym_dict[k].symbol_type == "method")
    pay = sym_dict[pay_key]
    calls = [c["target_name"] for c in pay.calls]
    assert any("verifyAccount" in c or "charge" in c for c in calls)


def test_cross_file_symbol_resolution_and_call_graph():
    file_a = parse_source_file(
        "src/services/user_service.ts",
        "TypeScript",
        '''export class UserService {
    findUser(id: string) {
        return { id, name: "Alice" };
    }
}
''',
    )
    file_b = parse_source_file(
        "src/controllers/user_controller.ts",
        "TypeScript",
        '''import { UserService } from '../services/user_service';

export class UserController {
    handleRequest(id: string) {
        const svc = new UserService();
        return svc.findUser(id);
    }

    registerCallback(callback: Function) {
        callback();
    }

    useExternal() {
        console.log("External call");
    }
}
''',
    )

    symbol_resolver.index_repository_files([file_a, file_b])
    call_graph = symbol_resolver.generate_repository_call_graph()

    # 1. Direct cross-file call resolution
    handle_req_calls = [
        c for c in file_b.symbols if c.name == "UserController.handleRequest"
    ][0].calls
    resolved_find = symbol_resolver.resolve_call(
        "src/controllers/user_controller.ts",
        "UserController.handleRequest",
        handle_req_calls[0],
    )
    assert resolved_find.resolution_type in ("direct", "inferred")
    assert resolved_find.target_file == "src/services/user_service.ts"

    # 2. Indirect callback call resolution
    callback_call = {"target_name": "callback", "expression": "callback()", "call_type": "indirect", "line_number": 10}
    resolved_indirect = symbol_resolver.resolve_call(
        "src/controllers/user_controller.ts",
        "UserController.registerCallback",
        callback_call,
    )
    assert resolved_indirect.resolution_type == "indirect"

    # 3. Unresolved external library call
    external_call = {"target_name": "console.log", "expression": "console.log()", "call_type": "object", "line_number": 14}
    resolved_unresolved = symbol_resolver.resolve_call(
        "src/controllers/user_controller.ts",
        "UserController.useExternal",
        external_call,
    )
    assert resolved_unresolved.resolution_type == "unresolved"

    # 4. Verify Call Graph stats
    stats = call_graph["stats"]
    assert stats["total_calls"] >= 2
    assert "nodes" in call_graph
    assert len(call_graph["nodes"]) >= 3


def test_multi_language_indexing_and_retrieval_end_to_end():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        test_uid = uuid.uuid4().hex[:6]
        repo = Repository(
            name=f"multi-lang-{test_uid}",
            owner="codepilot",
            full_name=f"codepilot/multi-lang-{test_uid}",
            url=f"https://github.com/codepilot/multi-lang-{test_uid}",
            status="indexing",
        )
        db.add(repo)
        db.commit()
        db.refresh(repo)

        ts_code = '''export interface OrderDTO {
    id: string;
    total: number;
}

export class OrderService {
    processOrder(order: OrderDTO) {
        this.validate(order);
        return { status: "processed" };
    }
}
'''
        go_code = '''package main

type PaymentProcessor struct {
    APIKey string
}

func (p *PaymentProcessor) Charge(amount int) bool {
    return amount > 0
}
'''
        repo_data = {
            "metadata": {
                "name": repo.name,
                "owner": repo.owner,
                "full_name": repo.full_name,
                "url": repo.url,
                "default_branch": "main",
                "latest_commit_sha": "abc1234",
                "primary_language": "TypeScript",
                "languages": {"TypeScript": 60.0, "Go": 40.0},
                "frameworks": ["Express"],
                "file_count": 2,
                "important_files": ["src/order.ts", "cmd/payment.go"],
            },
            "files": [
                {
                    "file_path": "src/order.ts",
                    "content": ts_code,
                    "size_bytes": len(ts_code),
                    "language": "TypeScript",
                    "sha": "sha_ts",
                    "is_important": True,
                    "module_role": "service",
                },
                {
                    "file_path": "cmd/payment.go",
                    "content": go_code,
                    "size_bytes": len(go_code),
                    "language": "Go",
                    "sha": "sha_go",
                    "is_important": True,
                    "module_role": "service",
                },
            ],
        }

        job = IndexingJob(repository_id=repo.id, status="running", stage="indexing", logs=[])
        db.add(job)
        db.commit()
        db.refresh(job)

        repository_indexer.index_loaded_repository(db=db, repository=repo, job=job, loaded_data=repo_data)

        # 1. Query TypeScript Interface OrderDTO
        res_ts = retriever.retrieve_with_diagnostics(
            db=db,
            repository_id=repo.id,
            query="Where is OrderDTO interface and what are its fields?",
        )
        assert res_ts["status"] == "sufficient"
        assert any("src/order.ts" in c.get("file_path", "") for c in res_ts["chunks"])
        assert any("OrderDTO" in c.get("symbol_name", "") for c in res_ts["chunks"])

        # 2. Query Go PaymentProcessor struct & method
        res_go = retriever.retrieve_with_diagnostics(
            db=db,
            repository_id=repo.id,
            query="Explain how PaymentProcessor.Charge works in Go",
        )
        assert res_go["status"] == "sufficient"
        assert any("cmd/payment.go" in c.get("file_path", "") for c in res_go["chunks"])
        assert any("PaymentProcessor" in c.get("symbol_name", "") for c in res_go["chunks"])

        # 3. Flow extraction for TypeScript method
        ts_flow = extract_function_flow(
            content=ts_code,
            file_path="src/order.ts",
            base_line=6,
            parent_class="OrderService",
            language="TypeScript",
        )
        assert ts_flow is not None
        assert ts_flow.function_name == "processOrder"
        assert any("this.validate" in c.target_name for c in ts_flow.self_calls)
    finally:
        db.close()
